"""Persistent interactive Bash session backed by a pseudo-terminal.

The public API is intentionally kept compatible with the original
implementation: CommandResult, the three exception classes, and all
PersistentShell methods retain their names and signatures.

States:
    completed: the foreground shell evaluation returned and its exit status
        was captured.
    waiting_for_input: output resembles a recognized interactive prompt.
    idle: no output arrived during the requested wait interval. The command
        may still be running or waiting silently.
    running: output arrived during the wait interval, but the command did not
        complete before the interval ended.

This is a POSIX implementation and relies on pty.fork().
"""

from __future__ import annotations

import errno
import fcntl
import math
import os
import pty
import queue
import re
import selectors
import select
import shlex
import signal
import struct
import termios
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class CommandResult:
    """Result of running, polling, or providing input to a command."""

    output: str
    state: str
    exit_code: Optional[int] = None
    # Late output from completed background jobs is kept separate.
    session_output: str = ""


class ShellSessionError(RuntimeError):
    """Base exception for errors raised by a persistent shell session."""


class ShellSessionClosed(ShellSessionError):
    """Raised when an operation cannot proceed because the shell is closed."""


class PersistentShell:
    """Run commands in one interactive Bash process while retaining shell state.

    Public operations are serialized with a re-entrant lock. A single
    PersistentShell instance therefore supports calls from multiple threads,
    but it executes only one submitted command at a time.

    A wait interval does not prove that a command needs input. Prompt detection
    is heuristic; callers can send input in either active state.
    """

    _ANSI_ESCAPE = re.compile(
        rb"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1B\\))"
    )
    _ANSI_ESCAPE_TEXT = re.compile(
        r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1B\\))"
    )

    # Prompt detection is deliberately heuristic. Keep this list broad enough
    # for common CLI prompts without treating every line ending in '?' as input.
    _PROMPT = re.compile(
        r"(?:"
        r"(?:\[sudo\]\s*)?password(?:\s+for\s+[^:\n]+)?\s*:\s*|"
        r"passphrase\s*:\s*|"
        r"\[sudo[^\]]*\]\s*|"
        r"\[y/n\]\s*|\[y/N\]\s*|\[Y/n\]\s*|"
        r"\(y/n\)\s*|\(yes/no\)\s*|"
        r"(?:continue|proceed)\?\s*|"
        r"(?:are you sure|do you want to continue)[^\n]*(?:\?|(?:yes/no|y/n))\s*|"
        r"(?:enter|input|value)\s*:\s*|"
        r"press\s+(?:enter|return)\s+to\s+continue\s*|"
        r"overwrite[^\n]*(?:\?|(?:y/n|y/N))\s*"
        r")$",
        re.IGNORECASE,
    )

    _NUM_OF_ALLOWED_ERRORS = 3
    
    # A non-blocking PTY write can remain back-pressured. Avoid waiting forever.
    _WRITE_TIMEOUT = 30.0
    _PTY_COLUMNS = 120
    _PTY_ROWS = 40
    _COMMAND_OUTPUT_LIMIT = 16 * 1024 * 1024
    _SESSION_OUTPUT_LIMIT = 1024 * 1024

    def __init__(
        self,
        shell: str = "bash",
        idle_timeout: float = 1.0,
        encoding: str = "utf-8",
    ) -> None:
        """Start an interactive shell and configure command polling."""
        self._validate_timeout(idle_timeout, "idle_timeout")
        self.shell = shell
        self.idle_timeout = float(idle_timeout)
        self.encoding = encoding
        self._lock = threading.RLock()
        self._session_output_condition = threading.Condition()
        self._session_output = bytearray()
        self._session_output_truncated = False
        self._output_pump_commands: queue.SimpleQueue[Optional[int]] = (
            queue.SimpleQueue()
        )
        self._output_pump_read_fd: Optional[int] = None
        self._output_pump_write_fd: Optional[int] = None
        self._output_pump_thread: Optional[threading.Thread] = None
        self._active_output_fd: Optional[int] = None
        self._active_output_slave_fd: Optional[int] = None
        self._start_output_pump()
        try:
            self._start_session()
        except BaseException:
            self._stop_output_pump()
            raise
        self._num_of_encountered_errors = 0

    def _start_session(self) -> None:
        """Initialize Python-side state and launch a clean interactive shell."""
        self._active_marker: Optional[bytes] = None
        self._active_status_pattern: Optional[re.Pattern[bytes]] = None
        self._active_output = bytearray()
        self._active_output_truncated = False
        with self._session_output_condition:
            self._session_output.clear()
            self._session_output_truncated = False
        # _buffer may contain the beginning of a completion marker. It must
        # survive idle returns; moving it to _active_output would lose markers
        # split across separate poll() calls.
        self._buffer = bytearray()
        self._closed = False
        self._reaped = False
        self._group_cleanup_attempted = False
        self._pty_eof = False
        self._fd: Optional[int] = None

        pid, fd = pty.fork()
        if pid == 0:  # pragma: no cover - executed in child
            env = os.environ.copy()
            env.update({"PS1": "", "PS2": "", "TERM": "dumb"})
            os.execvpe(
                self.shell,
                [self.shell, "--noprofile", "--norc", "-i"],
                env,
            )
            os._exit(127)

        self._pid, self._fd = pid, fd
        try:
            os.set_blocking(fd, False)
            self._set_terminal_size()
            self._disable_echo()
            self._drain_startup()
            if self._reap_nonblocking():
                self._closed = True
                raise ShellSessionClosed(
                    f"The shell process did not start: {self.shell}"
                )
        except Exception:
            self._closed = True
            if not self._reaped:
                try:
                    os.killpg(self._pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            try:
                self._close_fd()
            except OSError:
                pass
            try:
                os.waitpid(self._pid, 0)
            except (ChildProcessError, OSError):
                pass
            self._reaped = True
            raise

    def _set_terminal_size(self) -> None:
        """Set predictable dimensions for terminal-aware child programs."""
        winsize = struct.pack(
            "HHHH", self._PTY_ROWS, self._PTY_COLUMNS, 0, 0
        )
        fcntl.ioctl(self._fd, termios.TIOCSWINSZ, winsize)

    def reset(self) -> None:
        """Discard all shell state and start a fresh session in this object."""
        with self._lock:
            self.close()
            self._start_output_pump()
            self._start_session()

    def is_alive(self) -> bool:
        """Return whether this shell process is open and its child is running."""
        with self._lock:
            return not self._closed and not self._reap_nonblocking()

    def run(
        self, command: str, timeout: Optional[float] = None
    ) -> CommandResult:
        """Run a command and collect output until completion or the wait expires.

        Commands execute in the existing shell, so working-directory,
        environment, and shell-variable changes persist across calls.
        """
        with self._lock:
            self._ensure_open()
            if self._active_marker is not None:
                self._num_of_encountered_errors += 1
                if self._num_of_encountered_errors >= self._NUM_OF_ALLOWED_ERRORS:
                    self.reset()
                else:
                    raise ValueError(
                    "A command is still active; poll or provide input first"
                )
            self._validate_timeout(timeout)

            token = uuid.uuid4().hex.encode("ascii")
            marker = b"__PERSISTENT_SHELL_" + token + b":"
            end = b"__END_" + token + b"__"
            self._active_marker = marker
            self._active_status_pattern = re.compile(
                rb"\r?\n"
                + re.escape(marker)
                + rb"([0-9]+)"
                + re.escape(end)
                + rb"\r?\n?"
            )
            self._active_output.clear()
            self._active_output_truncated = False

            output_master, output_slave = pty.openpty()
            output_path = os.ttyname(output_slave)
            fcntl.ioctl(
                output_slave,
                termios.TIOCSWINSZ,
                struct.pack("HHHH", self._PTY_ROWS, self._PTY_COLUMNS, 0, 0),
            )
            os.set_blocking(output_master, False)
            self._active_output_fd = output_master
            self._active_output_slave_fd = output_slave

            # Put eval in an if condition so a shell with `set -e` does not
            # exit merely because the submitted command returns non-zero.
            # Explicit `exit`, `exec`, or fatal shell errors can still end Bash.
            status_var = "__persistent_status_" + token.decode("ascii")
            quoted_command = shlex.quote(command)
            quoted_output_path = shlex.quote(output_path)
            wrapper = (
                f"if eval {quoted_command} > {quoted_output_path} 2>&1; then "
                f"{status_var}=0; else {status_var}=$?; fi; "
                f"printf '\\n%s%s%s\\n' "
                f"'{marker.decode('ascii')}' "
                f'"${status_var}" '
                f"'{end.decode('ascii')}'\n"
            )
            self._write(wrapper)
            return self._wait(timeout)

    def send_input(
        self,
        text: str,
        *,
        newline: bool = True,
        timeout: Optional[float] = None,
    ) -> CommandResult:
        """Send text to the active command, optionally pressing Enter."""
        with self._lock:
            self._ensure_open()
            if self._active_marker is None:
                raise ValueError("There is no active command")
            self._validate_timeout(timeout)
            self._write(text + ("\n" if newline else ""))
            return self._wait(timeout)

    def poll(self, timeout: Optional[float] = None) -> CommandResult:
        """Wait for and collect more output without sending input."""
        with self._lock:
            self._ensure_open()
            self._validate_timeout(timeout)
            if self._active_marker is None:
                wait_for = self.idle_timeout if timeout is None else float(timeout)
                deadline = time.monotonic() + wait_for
                with self._session_output_condition:
                    while not self._session_output:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            break
                        self._session_output_condition.wait(remaining)
                return self._result("idle")
            return self._wait(timeout)

    def close(self, grace_period: float = 1.0) -> None:
        """Terminate the shell process group and release the PTY.

        The process group is signalled even if the shell leader has already
        exited, because descendants may still be alive in that group.
        """
        with self._lock:
            if self._closed and self._reaped:
                # The shell leader may have exited while descendants remain in
                # its process group. Clean that group once even on this path.
                if not self._group_cleanup_attempted:
                    self._group_cleanup_attempted = True
                    self._signal_process_group(signal.SIGKILL)
                self._close_active_output_channel()
                self._stop_output_pump()
                self._close_fd()
                return

            self._closed = True
            try:
                grace = float(grace_period)
            except (TypeError, ValueError):
                grace = 0.0
            if not math.isfinite(grace):
                grace = 0.0
            deadline = time.monotonic() + max(0.0, grace)

            # Do not condition process-group signalling on the leader's
            # reaped state. A child may outlive the shell process.
            self._signal_process_group(signal.SIGHUP)

            while time.monotonic() < deadline:
                if self._reap_nonblocking():
                    break
                time.sleep(0.02)

            self._signal_process_group(signal.SIGKILL)
            self._group_cleanup_attempted = True
            self._close_active_output_channel()
            self._stop_output_pump()

            if not self._reaped:
                try:
                    os.waitpid(self._pid, 0)
                except ChildProcessError:
                    pass
                except OSError as exc:
                    if exc.errno != errno.EINTR:
                        pass
                self._reaped = True

            self._close_fd()

            self._active_marker = None
            self._active_status_pattern = None
            self._buffer.clear()
            self._active_output.clear()

    def _close_fd(self) -> None:
        """Close the PTY descriptor at most once."""
        fd, self._fd = self._fd, None
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass

    def _start_output_pump(self) -> None:
        """Start the single reader that drains completed commands' PTYs."""
        if self._output_pump_thread is not None:
            return
        self._output_pump_commands = queue.SimpleQueue()
        self._output_pump_read_fd, self._output_pump_write_fd = os.pipe()
        os.set_blocking(self._output_pump_read_fd, False)
        self._output_pump_thread = threading.Thread(
            target=self._output_pump_loop,
            name="persistent-shell-output-pump",
            daemon=True,
        )
        self._output_pump_thread.start()

    def _stop_output_pump(self) -> None:
        """Stop the output reader and close all retired command channels."""
        thread = self._output_pump_thread
        if thread is None:
            return
        self._output_pump_commands.put(None)
        try:
            os.write(self._output_pump_write_fd, b"x")
        except OSError:
            pass
        thread.join(timeout=2.0)
        for name in ("_output_pump_read_fd", "_output_pump_write_fd"):
            fd = getattr(self, name)
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
                setattr(self, name, None)
        self._output_pump_thread = None

    def _output_pump_loop(self) -> None:
        """Route output from completed commands into the session output buffer."""
        selector = selectors.DefaultSelector()
        read_fd = self._output_pump_read_fd
        selector.register(read_fd, selectors.EVENT_READ, None)
        stop = False
        while not stop:
            try:
                events = selector.select()
            except OSError:
                break
            for key, _ in events:
                if key.data is None:
                    try:
                        os.read(read_fd, 4096)
                    except OSError:
                        pass
                    while True:
                        try:
                            output_fd = self._output_pump_commands.get_nowait()
                        except queue.Empty:
                            break
                        if output_fd is None:
                            stop = True
                            break
                        try:
                            selector.register(
                                output_fd, selectors.EVENT_READ, output_fd
                            )
                        except (KeyError, OSError, ValueError):
                            try:
                                os.close(output_fd)
                            except OSError:
                                pass
                else:
                    output_fd = key.data
                    try:
                        chunk = os.read(output_fd, 65536)
                    except BlockingIOError:
                        continue
                    except OSError as exc:
                        if exc.errno not in (errno.EIO, errno.EBADF):
                            continue
                        chunk = b""
                    if not chunk:
                        try:
                            selector.unregister(output_fd)
                        except (KeyError, OSError, ValueError):
                            pass
                        try:
                            os.close(output_fd)
                        except OSError:
                            pass
                    else:
                        self._append_session_output(chunk)

        for key in list(selector.get_map().values()):
            if key.data is not None:
                try:
                    os.close(key.data)
                except OSError:
                    pass
        selector.close()

    def _append_session_output(self, chunk: bytes) -> None:
        """Keep up to 1 MiB of late output for retrieval through poll_command."""
        with self._session_output_condition:
            self._session_output.extend(chunk)
            excess = len(self._session_output) - self._SESSION_OUTPUT_LIMIT
            if excess > 0:
                del self._session_output[:excess]
                self._session_output_truncated = True
            self._session_output_condition.notify_all()

    def _take_session_output(self) -> str:
        """Return and clear any late output collected from prior commands."""
        with self._session_output_condition:
            data = bytes(self._session_output)
            self._session_output.clear()
            truncated = self._session_output_truncated
            self._session_output_truncated = False
        text = data.decode(self.encoding, errors="replace")
        text = (
            self._ANSI_ESCAPE_TEXT.sub("", text)
            .replace("\r\n", "\n")
            .replace("\r", "\n")
        )
        if truncated:
            text = "[earlier session output omitted]\n" + text
        return text

    def _append_active_output(self, chunk: bytes) -> None:
        """Keep the most recent 16 MiB of command output."""
        self._active_output.extend(chunk)
        excess = len(self._active_output) - self._COMMAND_OUTPUT_LIMIT
        if excess > 0:
            del self._active_output[:excess]
            self._active_output_truncated = True

    def _drain_active_output(self) -> None:
        """Append bytes already written to this command's output PTY."""
        fd = self._active_output_fd
        if fd is None:
            return
        for _ in range(16):
            try:
                chunk = os.read(fd, 65536)
            except BlockingIOError:
                return
            except OSError as exc:
                if exc.errno == errno.EINTR:
                    continue
                if exc.errno in (errno.EIO, errno.EBADF):
                    return
                raise
            if not chunk:
                return
            self._append_active_output(chunk)

    def _retire_active_output_channel(self) -> None:
        """Route output written after completion to the session output stream."""
        slave_fd, self._active_output_slave_fd = self._active_output_slave_fd, None
        if slave_fd is not None:
            try:
                os.close(slave_fd)
            except OSError:
                pass
        fd, self._active_output_fd = self._active_output_fd, None
        if fd is None:
            return
        self._drain_output_fd(fd)
        self._output_pump_commands.put(fd)
        try:
            os.write(self._output_pump_write_fd, b"x")
        except OSError:
            try:
                os.close(fd)
            except OSError:
                pass

    @staticmethod
    def _drain_output_fd(fd: int) -> None:
        """Set a retired PTY master nonblocking before handing it to the pump."""
        os.set_blocking(fd, False)

    def _close_active_output_channel(self) -> None:
        """Release the current command's output PTY, if any."""
        slave_fd, self._active_output_slave_fd = self._active_output_slave_fd, None
        if slave_fd is not None:
            try:
                os.close(slave_fd)
            except OSError:
                pass
        fd, self._active_output_fd = self._active_output_fd, None
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass

    def _signal_process_group(self, signum: int) -> None:
        """Signal this shell's process group if it still exists."""
        try:
            os.killpg(self._pid, signum)
        except (ProcessLookupError, PermissionError):
            pass

    def __enter__(self) -> "PersistentShell":
        """Return this open session for use as a context manager."""
        with self._lock:
            self._ensure_open()
            return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        """Close the session when leaving a `with` block."""
        self.close()

    @staticmethod
    def _validate_timeout(
        timeout: Optional[float], name: str = "timeout"
    ) -> None:
        """Reject negative, NaN, and infinite timeouts."""
        if timeout is None:
            return
        try:
            value = float(timeout)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must be a finite non-negative number") from exc
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be a finite non-negative number")

    def _wait(self, timeout: Optional[float]) -> CommandResult:
        """Collect output until completion or the fixed wait deadline."""
        wait_for = self.idle_timeout if timeout is None else float(timeout)
        deadline = time.monotonic() + wait_for
        received_output = False

        while True:
            remaining = max(0.0, deadline - time.monotonic())
            received = self._read_available(remaining)
            if received:
                received_output = True

            exit_code = self._extract_completion()
            if exit_code is not None:
                return self._result("completed", exit_code)

            if self._process_exited():
                self._closed = True
                raise ShellSessionClosed(
                    "The shell exited before the command completed"
                )

            if time.monotonic() >= deadline:
                state = (
                    "waiting_for_input"
                    if self._looks_like_prompt()
                    else "running" if received_output else "idle"
                )
                return self._result(state)

    def _looks_like_prompt(self) -> bool:
        """Return whether recent buffered terminal output matches a known prompt."""
        data = bytes(self._active_output + self._buffer)
        text = self._ANSI_ESCAPE.sub(b"", data).decode(
            self.encoding, errors="replace"
        )
        text = text.replace("\r", "\n")
        return bool(self._PROMPT.search(text[-512:]))

    def _read_available(self, timeout: float) -> bool:
        """Read currently available PTY bytes, waiting at most `timeout`."""
        received = False
        end_time = time.monotonic() + max(0.0, timeout)

        while True:
            remaining = max(0.0, end_time - time.monotonic())
            try:
                read_fds = [self._fd]
                if self._active_output_fd is not None:
                    read_fds.append(self._active_output_fd)
                readable, _, _ = select.select(read_fds, [], [], remaining)
            except InterruptedError:
                if time.monotonic() >= end_time:
                    return received
                continue

            if not readable:
                return received

            for ready_fd in readable:
                # Bound each drain so continuous output cannot starve the
                # deadline or prevent the other PTY from being read.
                for _ in range(16):
                    try:
                        chunk = os.read(ready_fd, 65536)
                    except BlockingIOError:
                        break
                    except OSError as exc:
                        if exc.errno == errno.EIO:
                            if ready_fd == self._fd:
                                self._pty_eof = True
                            else:
                                self._close_active_output_channel()
                            break
                        if exc.errno == errno.EINTR:
                            continue
                        raise

                    if not chunk:
                        if ready_fd == self._fd:
                            self._pty_eof = True
                        else:
                            self._close_active_output_channel()
                        break

                    if ready_fd == self._fd:
                        self._buffer.extend(chunk)
                    else:
                        self._append_active_output(chunk)
                    received = True

            # Drain all currently available data, then return. select() on the
            # next _wait iteration will observe any later output.
            return received

    def _extract_completion(self) -> Optional[int]:
        """Consume the completion marker while retaining incomplete suffixes."""
        pattern = self._active_status_pattern
        if pattern is None:
            return None

        match = pattern.search(self._buffer)
        if match is None:
            # Keep enough trailing bytes for the marker, status digits, end
            # token, and optional line ending to arrive in later PTY reads.
            marker = self._active_marker or b""
            keep = len(marker) + 64
            flush = max(0, len(self._buffer) - keep)
            if flush:
                self._append_active_output(self._buffer[:flush])
                del self._buffer[:flush]
            return None

        status = match.group(1)
        self._drain_active_output()
        self._append_active_output(self._buffer[:match.start()])
        del self._buffer[:match.end()]
        self._active_marker = None
        self._active_status_pattern = None
        self._retire_active_output_channel()

        try:
            return int(status.decode("ascii"))
        except ValueError:
            return 1

    def _result(
        self, state: str, exit_code: Optional[int] = None
    ) -> CommandResult:
        """Build a result from safe accumulated output.

        Crucially, do not flush `_buffer` here: its suffix may be a partial
        completion marker that must be matched during a later poll().
        """
        data = bytes(self._active_output)
        self._active_output.clear()
        truncated = self._active_output_truncated
        self._active_output_truncated = False

        text = data.decode(self.encoding, errors="replace")
        text = (
            self._ANSI_ESCAPE_TEXT.sub("", text)
            .replace("\r\n", "\n")
            .replace("\r", "\n")
        )
        if truncated:
            text = "[earlier command output omitted]\n" + text

        # PTY applications may use backspace to erase terminal characters.
        cleaned = []
        for char in text:
            if char == "\b":
                if cleaned and cleaned[-1] != "\n":
                    cleaned.pop()
            else:
                cleaned.append(char)

        return CommandResult(
            "".join(cleaned), state, exit_code, self._take_session_output()
        )

    def _write(self, text: str) -> None:
        """Write all encoded text to the PTY, handling partial/nonblocking writes."""
        view = memoryview(text.encode(self.encoding))
        deadline = time.monotonic() + self._WRITE_TIMEOUT

        while view:
            self._ensure_open()
            try:
                written = os.write(self._fd, view)
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Timed out writing to the shell terminal")
                try:
                    _, writable, _ = select.select([], [self._fd], [], remaining)
                except InterruptedError:
                    continue
                if not writable:
                    raise TimeoutError("Timed out writing to the shell terminal")
                continue
            except OSError as exc:
                if exc.errno in (errno.EIO, errno.EBADF):
                    self._closed = True
                    raise ShellSessionClosed(
                        "Cannot write to the shell terminal"
                    ) from exc
                if exc.errno == errno.EINTR:
                    continue
                raise

            if written == 0:
                self._closed = True
                raise ShellSessionClosed("Cannot write to the shell terminal")
            view = view[written:]

    def _disable_echo(self) -> None:
        """Disable PTY echo so input is not duplicated in captured output."""
        attrs = termios.tcgetattr(self._fd)
        attrs[3] &= ~termios.ECHO
        termios.tcsetattr(self._fd, termios.TCSANOW, attrs)

    def _drain_startup(self) -> None:
        """Discard initial shell startup output so it cannot pollute results."""
        deadline = time.monotonic() + 0.1
        while time.monotonic() < deadline:
            remaining = max(0.0, deadline - time.monotonic())
            try:
                readable, _, _ = select.select([self._fd], [], [], remaining)
                if not readable:
                    break
                while True:
                    try:
                        if not os.read(self._fd, 65536):
                            self._pty_eof = True
                            return
                    except BlockingIOError:
                        break
                    except OSError as exc:
                        if exc.errno in (errno.EIO, errno.EBADF):
                            self._pty_eof = True
                            return
                        if exc.errno == errno.EINTR:
                            continue
                        raise
            except InterruptedError:
                continue

    def _reap_nonblocking(self) -> bool:
        """Check whether the child has exited and reap it without blocking."""
        if self._reaped:
            return True
        while True:
            try:
                pid, _ = os.waitpid(self._pid, os.WNOHANG)
                break
            except InterruptedError:
                continue
            except ChildProcessError:
                pid = self._pid
                break

        if pid == self._pid:
            self._reaped = True
        return self._reaped

    def _process_exited(self) -> bool:
        """Return whether the shell child process has exited."""
        return self._reap_nonblocking()

    def _ensure_open(self) -> None:
        """Raise ShellSessionClosed if this session has been closed."""
        if self._closed:
            raise ShellSessionClosed("The shell session is closed")


if __name__ == "__main__":
    with PersistentShell() as shell:
        result = shell.run("printf 'hello\\n'")
        print(result.output, result.state, result.exit_code)
