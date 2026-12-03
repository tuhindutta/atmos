# Architecture and conventions relevant to this evolution

Atmos is a locally run Python assistant with a browser UI. `atmos.py` initializes the FastAPI app; `agents/` contains master/child agents, tools, prompts, and SQLite memory; `shell/` implements the persistent shell; `web/` is the client; `prompts/` contains agent protocols. `.atmos/` holds local resources, runtime data, skills, and MCP definitions. `README.md` documents setup, startup, loopback binding, and resource locations.

Skills are Markdown instructions with YAML front matter (`name`, `description`) and operational sections. The neighboring MCP skill is prescriptive and separates creation, registry updates, and verification. No repository-level `AGENTS.md` or general test/lint configuration was found in the inspected paths. Do not infer absent test infrastructure as proof of no tests; discover existing test files and commands per future objective.

This maintenance change affects only the evolution skill. Architecture details outside skill discovery and project conventions were not needed.
