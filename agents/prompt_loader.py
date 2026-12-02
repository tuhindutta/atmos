"""Load the prompts used to configure Atmos agents."""

from __future__ import annotations

from pathlib import Path


PROMPTS_DIRECTORY = Path(__file__).resolve().parent.parent / "prompts"


def load_master_agent_prompt() -> str:
    """Load the master prompt together with its referenced protocols."""
    master_prompt = (PROMPTS_DIRECTORY / "master_agent_prompt.md").read_text(
        encoding="utf-8"
    )
    protocols = (
        "execution_protocol.md",
        "delegation_protocol.md",
        "memory_protocol.md",
    )
    protocol_text = [
        (PROMPTS_DIRECTORY / protocol).read_text(encoding="utf-8")
        for protocol in protocols
    ]
    return f"{master_prompt.rstrip()}\n\n" + "\n\n".join(protocol_text)


def append_execution_protocol(system_prompt: str) -> str:
    """Add the execution protocol to a caller-provided agent prompt."""
    execution_protocol = (PROMPTS_DIRECTORY / "execution_protocol.md").read_text(
        encoding="utf-8"
    )
    return f"{system_prompt.rstrip()}\n\n{execution_protocol}"


__all__ = ["append_execution_protocol", "load_master_agent_prompt"]
