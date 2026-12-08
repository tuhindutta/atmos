"""LangChain tools for the persistent-shell HTTP API."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from langchain_core.tools import BaseTool, tool


def _post(
    base_url: str,
    endpoint: str,
    payload: dict[str, Any],
    quiet_timeout: float,
) -> dict[str, Any]:
    """POST one operation and normalize transport/API errors for tool callers."""
    try:
        timeout_value = float(quiet_timeout)
    except (TypeError, ValueError) as exc:
        raise ValueError("timeout must be a finite non-negative number") from exc
    if not math.isfinite(timeout_value) or timeout_value < 0:
        raise ValueError("timeout must be a finite non-negative number")

    request = Request(
        f"{base_url.rstrip('/')}/{endpoint.lstrip('/')}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=max(timeout_value + 5.0, 5.0)) as response:
            result = json.load(response)
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Persistent shell API returned HTTP {exc.code}: {detail}"
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise RuntimeError(f"Could not connect to the persistent shell API: {reason}") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RuntimeError("Persistent shell API returned invalid JSON") from exc

    if not isinstance(result, dict):
        raise RuntimeError("Persistent shell API returned an invalid response")
    return result


def create_shell_tools(base_url: str | Callable[[], str]) -> list[BaseTool]:
    """Create shell tools bound to a fixed or dynamically selected API URL."""

    def get_api_url() -> str:
        api_url = base_url if isinstance(base_url, str) else base_url()
        if not api_url:
            raise RuntimeError("Start the persistent terminal before using shell tools")
        return api_url.rstrip("/")

    @tool
    def run_command(command: str, timeout: float = 1.0) -> dict[str, Any]:
        """Run a command in the persistent shell.

        The session runs one foreground command at a time. A new command while
        one is active returns HTTP 409; do not issue overlapping calls. Timeout
        limits how long this call waits, not how long the command may run. If
        the result state is ``idle``, ``running``, or ``waiting_for_input``,
        continue with ``poll_command`` or send needed input with
        ``send_command_input``.
        """
        return _post(
            get_api_url(), "run", {"command": command, "timeout": timeout}, timeout
        )

    @tool
    def poll_command(timeout: float = 1.0) -> dict[str, Any]:
        """Wait for active-command or late background-job output.

        Output emitted after a foreground command returns is reported separately
        in ``session_output`` and is never mixed into a later command's output.
        Use this to collect late output from background jobs started with ``&``.
        With no foreground command active, this waits for late session output
        or until the timeout expires. The session buffer keeps its most recent
        1 MiB and marks when older output was omitted.
        """
        return _post(get_api_url(), "poll", {"timeout": timeout}, timeout)

    @tool
    def send_command_input(
        text: str, newline: bool = True, timeout: float = 1.0
    ) -> dict[str, Any]:
        """Send input to a command waiting for terminal input."""
        return _post(
            get_api_url(),
            "send_input",
            {"text": text, "newline": newline, "timeout": timeout},
            timeout,
        )

    @tool
    def reset_shell() -> dict[str, Any]:
        """Terminate the active command and reset the persistent shell session."""
        return _post(get_api_url(), "reset", {}, 0)

    return [run_command, poll_command, send_command_input, reset_shell]


__all__ = ["create_shell_tools"]
