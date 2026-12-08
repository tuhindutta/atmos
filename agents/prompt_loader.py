"""Load the prompts used to configure Atmos agents."""

from __future__ import annotations

from pathlib import Path


PROMPTS_DIRECTORY = Path(__file__).resolve().parent.parent / "prompts"

MASTER_AGENT_PROMPT = "master_agent_prompt.md"
PROTOCOL_PROMPTS = (
    "execution_protocol.md",
    "delegation_protocol.md",
    "memory_protocol.md",
    "long_term_memory.md",
)


def _read_prompt(filename: str) -> str:
    """Read a prompt file and provide a clear error if it is missing."""
    path = PROMPTS_DIRECTORY / filename
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"Required prompt file not found: {path}"
        ) from exc


def load_master_agent_prompt() -> str:
    """Load the master prompt together with its referenced protocols."""
    sections = [_read_prompt(MASTER_AGENT_PROMPT)]
    sections.extend(_read_prompt(protocol) for protocol in PROTOCOL_PROMPTS)
    return "\n\n".join(section for section in sections if section)


def append_execution_protocol(system_prompt: str) -> str:
    """Add the execution protocol to a caller-provided agent prompt."""
    base_prompt = system_prompt.strip()
    execution_protocol = _read_prompt("execution_protocol.md")
    sections = [base_prompt, execution_protocol]
    return "\n\n".join(section for section in sections if section)


__all__ = [
    "MASTER_AGENT_PROMPT",
    "PROTOCOL_PROMPTS",
    "PROMPTS_DIRECTORY",
    "append_execution_protocol",
    "load_master_agent_prompt",
]
