"""LangChain tools to start, use, and stop an owned persistent-shell API."""

from __future__ import annotations

import json
import socket
import time
from dataclasses import dataclass
from subprocess import Popen
from threading import Lock
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from langchain_core.tools import BaseTool, tool

from shell.create_shell_persistent_fastapi_script import Shell
from shell.persistent_shell_tools import create_shell_tools

PORT_ATTEMPTS = 5


@dataclass
class _ActiveShell:
    shell: Shell
    process: Popen[bytes]
    port: int


def _is_port_available(port: int) -> bool:
    """Check a loopback port just before launch (a small TOCTOU remains)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as candidate:
        candidate.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            candidate.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _ephemeral_port() -> int:
    """Ask the OS for a currently free candidate port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as candidate:
        candidate.bind(("127.0.0.1", 0))
        return int(candidate.getsockname()[1])


def _is_healthy(base_url: str, instance_id: str) -> bool:
    """Require both shell readiness and this generated API's ownership token."""
    try:
        with urlopen(f"{base_url}/health", timeout=1) as response:
            body = json.load(response)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError):
        return False
    return (
        isinstance(body, dict)
        and body.get("status") == "ok"
        and body.get("instance_id") == instance_id
    )


def _cleanup(active: _ActiveShell) -> None:
    """Stop the process owned by the Shell object and remove its script."""
    try:
        active.shell.stop()
    finally:
        active.shell.delete_shell_instance()


def create_persistent_shell_manager_tools(
    python_runtime: str = "./.venv/bin/python",
    port: int = 8082,
    path: str = "./shell_api.py",
    startup_timeout: float = 10.0,
) -> list[BaseTool]:
    """Create manager and shell tools for a loopback Bash API.

    The manager attempts five ports. ``port=0`` asks the OS for a fresh
    candidate before each attempt. A bind-to-launch race cannot be removed
    without passing a prebound socket to uvicorn, so every startup is verified
    against an instance id embedded in its unique generated script.
    """
    if startup_timeout <= 0:
        raise ValueError("startup_timeout must be positive")
    if not 0 <= port <= 65535 - PORT_ATTEMPTS + 1:
        raise ValueError(
            f"port must be between 0 and {65535 - PORT_ATTEMPTS + 1}"
        )

    active: _ActiveShell | None = None
    lock = Lock()

    def active_base_url() -> str:
        with lock:
            if active is None or active.process.poll() is not None:
                raise RuntimeError(
                    "Start the persistent terminal before using shell tools"
                )
            return f"http://127.0.0.1:{active.port}"

    shell_tools = create_shell_tools(active_base_url)

    @tool
    def start_persistent_terminal() -> dict[str, Any]:
        """Start or recover the local persistent terminal API."""
        nonlocal active
        with lock:
            if active is not None:
                if (
                    active.process.poll() is None
                    and _is_healthy(
                        f"http://127.0.0.1:{active.port}", active.shell.instance_id
                    )
                ):
                    return {
                        "status": "already_running",
                        "base_url": f"http://127.0.0.1:{active.port}",
                        "port": active.port,
                        "shell_tools": [tool_item.name for tool_item in shell_tools],
                    }
                _cleanup(active)
                active = None

            attempted_ports: list[int] = []
            failures: list[str] = []
            for _ in range(PORT_ATTEMPTS):
                candidate_port = port if port else _ephemeral_port()
                if candidate_port in attempted_ports:
                    candidate_port = _ephemeral_port()
                attempted_ports.append(candidate_port)
                if not _is_port_available(candidate_port):
                    failures.append(f"{candidate_port} is occupied")
                    continue

                shell = Shell(python_runtime, path, candidate_port)
                process: Popen[bytes] | None = None
                try:
                    shell.create_shell_instance()
                    process = shell.launch()
                except (OSError, RuntimeError) as exc:
                    if process is not None:
                        shell.stop()
                    shell.delete_shell_instance()
                    return {
                        "status": "error",
                        "message": f"Could not launch the shell API: {exc}",
                        "attempted_ports": attempted_ports,
                    }

                deadline = time.monotonic() + startup_timeout
                base_url = f"http://127.0.0.1:{candidate_port}"
                while time.monotonic() < deadline:
                    exit_code = process.poll()
                    if exit_code is not None:
                        failures.append(
                            f"{candidate_port} exited during startup with code {exit_code}"
                        )
                        break
                    if _is_healthy(base_url, shell.instance_id):
                        active = _ActiveShell(shell, process, candidate_port)
                        return {
                            "status": "started",
                            "base_url": base_url,
                            "port": candidate_port,
                            "shell_tools": [tool_item.name for tool_item in shell_tools],
                            "attempted_ports": attempted_ports,
                        }
                    time.sleep(0.1)
                else:
                    failures.append(
                        f"{candidate_port} did not become ready within "
                        f"{startup_timeout:g} seconds"
                    )

                _cleanup(_ActiveShell(shell, process, candidate_port))

            return {
                "status": "error",
                "message": (
                    f"Could not start the persistent shell after {len(attempted_ports)} "
                    f"attempts: " + "; ".join(failures)
                ),
                "attempted_ports": attempted_ports,
            }

    @tool
    def stop_persistent_terminal() -> dict[str, Any]:
        """Stop this manager's API process and remove its generated script."""
        nonlocal active
        with lock:
            if active is None:
                return {"status": "not_running"}
            port_to_stop = active.port
            try:
                active.shell.stop()
            finally:
                script_deleted = active.shell.delete_shell_instance()
                active = None
            return {
                "status": "stopped",
                "port": port_to_stop,
                "script_deleted": script_deleted,
            }

    return [start_persistent_terminal, *shell_tools, stop_persistent_terminal]


__all__ = ["create_persistent_shell_manager_tools"]
