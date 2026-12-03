# Objective

Enhance the Atmos evolution skill so a clear user request can be carried through planning, scaffold/harness inspection, implementation in the intended project locations, validation, failure recovery, and a complete report.

- **Evolution types:** capability and workflow/architecture.
- **In scope:** `.atmos/skills/evolution/SKILL.md`; artifacts created for this run under this run directory.
- **Out of scope:** application code changes in this skill-maintenance task; modifying existing evolution records.
- **Acceptance criteria:** (1) future run artifacts are required to remain below `.atmos/skills/evolution/`; (2) workflow enables end-to-end implementation in intended target paths and inspects repository conventions/harness; (3) safety includes dirty-worktree awareness, secret exclusion, backups, bounded validation/fix attempts, rollback, and truthful reporting; (4) this skill update passes a structural/manual review.
- **Verification:** inspect the resulting skill against each criterion and run Markdown/structure checks if available.
- **Source repository:** `/home/tkdutta/Desktop/atmos`; exact implementation change is to its evolution skill only.
