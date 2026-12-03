"""Create and own one generated FastAPI process for a persistent shell."""

from __future__ import annotations

import os
import signal
import subprocess
import tempfile
import uuid
from pathlib import Path


class Shell:
    """Manage only the API process and script created by this instance.

    ``path`` remains the requested script path for compatibility. A unique
    sibling file is generated from it so simultaneous managers never
    overwrite or delete one another's script.
    """

    def __init__(self, python_runtime_path: str, path: str, port: int):
        self.python_runtime_path = python_runtime_path
        self.port = port
        self.path = path
        self.requested_path = Path(path).expanduser()
        self.script_path: Path | None = None
        self.instance_id = uuid.uuid4().hex
        self._process: subprocess.Popen[bytes] | None = None

    def create_shell_instance(self) -> Path:
        """Render the API template atomically to an owned unique script."""
        template_path = Path(__file__).with_name("persistent_shell_api.txt")
        template = template_path.read_text(encoding="utf-8")
        rendered = template.replace("__PORT__", str(self.port)).replace(
            "__INSTANCE_ID__", self.instance_id
        )

        requested = self.requested_path
        target_dir = requested.parent if str(requested.parent) else Path(".")
        target_dir.mkdir(parents=True, exist_ok=True)
        suffix = requested.suffix or ".py"
        stem = requested.stem if requested.suffix else requested.name
        fd, generated = tempfile.mkstemp(
            prefix=f".{stem}.{os.getpid()}.{self.instance_id}.",
            suffix=suffix,
            dir=target_dir,
            text=True,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(rendered)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            try:
                os.unlink(generated)
            except FileNotFoundError:
                pass
            raise

        self.script_path = Path(generated).resolve()
        return self.script_path

    def launch(self) -> subprocess.Popen[bytes]:
        """Start the API as an owned process group and return its process."""
        if self.script_path is None:
            raise RuntimeError("Create the shell API script before launching it")
        if self._process is not None and self._process.poll() is None:
            raise RuntimeError("The FastAPI server is already running")

        project_root = Path(__file__).resolve().parent.parent
        script_path = self.script_path.resolve()
        env = os.environ.copy()
        existing_pythonpath = env.get("PYTHONPATH")
        env["PYTHONPATH"] = os.pathsep.join(
            item for item in (str(project_root), existing_pythonpath) if item
        )
        kwargs: dict[str, object] = {
            "cwd": str(project_root),
            "env": env,
            "stdin": subprocess.DEVNULL,
            "start_new_session": os.name == "posix",
        }
        self._process = subprocess.Popen(
            [self.python_runtime_path, str(script_path)], **kwargs
        )
        return self._process

    def stop(self, grace_period: float = 5.0) -> bool:
        """Stop only this instance's process group; never signal by TCP port."""
        process = self._process
        if process is None:
            return False
        if process.poll() is not None:
            return False

        if os.name == "posix":
            self._signal_group(process.pid, signal.SIGTERM)
        else:  # pragma: no cover - native Windows is not a supported PTY host
            process.terminate()
        try:
            process.wait(timeout=max(0.0, grace_period))
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                self._signal_group(process.pid, signal.SIGKILL)
            else:  # pragma: no cover
                process.kill()
            process.wait()
        return True

    @staticmethod
    def _signal_group(process_id: int, signum: int) -> None:
        try:
            os.killpg(process_id, signum)
        except (ProcessLookupError, PermissionError):
            pass

    def delete_shell_instance(self) -> bool:
        """Delete only the unique script created by this object."""
        if self.script_path is None:
            return False
        try:
            self.script_path.unlink()
        except FileNotFoundError:
            return False
        self.script_path = None
        return True
