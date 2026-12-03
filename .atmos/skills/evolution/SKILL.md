---
name: evolution
description: Evolve Atmos through a scoped, evidence-based workflow that plans, implements, verifies, and reports changes end to end.
---

# Atmos evolution

Use this skill when the user asks to improve, extend, redesign, or evaluate
Atmos itself. Classify the work as one or more of cognitive (reasoning and
planning), capability (tools, skills, agents, integrations), architectural
(orchestration, state, memory, lifecycle), or performance (measured execution
quality, latency, or resource use).

## Non-negotiable rules

- Put every artifact created during an evolution run—including plans, notes,
  state, logs, snapshots, backups, test output, and diffs—inside that run's
  directory under `.atmos/skills/evolution/runs/`. Do not write run artifacts
  to `.atmos/evolutions/`, a system temp directory, or another project path.
- Make implementation changes in the actual project files and locations that
  own the behavior. The run directory is for workflow artifacts, not a staging
  clone or a substitute implementation tree.
- Inspect `git status --short --branch` before editing. Preserve unrelated
  user changes; do not overwrite, revert, stage, commit, or include them in
  this evolution. If an existing change overlaps a target file, inspect it and
  preserve it in the edit, or ask how to proceed if safe separation is unclear.
- Preserve secrets. Do not print, copy, or record values from `.env`, `.env.*`,
  credentials, private keys, tokens, or other secret-bearing files. Keep test
  output and logs in the run directory and redact secrets before recording.
- Keep changes limited to the user's objective. Do not claim an improvement
  without evidence, and report assumptions, skipped checks, and failures
  plainly.
- Do not commit, push, merge, publish, or make external service changes unless
  the user explicitly requests that action.

## Run directory and artifacts

Create a unique run directory for each evolution:

`.atmos/skills/evolution/runs/YYYYMMDD-HHMMSS-<short-kebab-case-slug>/`

Use local time. If the name already exists, append `-2`, `-3`, and so on;
never reuse an existing run directory. Keep all artifacts for the run beneath
it. At minimum create:

- `objective.md`: request, evolution type(s), scope, measurable acceptance
  criteria, verification method, and relevant constraints;
- `architecture.md`: evidence-based orientation to the scaffold/harness and
  components relevant to the request;
- `current_status.md`: initial worktree state, baseline evidence, progress,
  exact checks and outcomes, and any blockers;
- `plan.md`: prerequisites, files/components, ordered implementation steps,
  validation, rollback, stop conditions, and out-of-scope areas;
- `baseline/`: copies of only the in-scope files that may be changed, captured
  before editing. Record newly created paths as absent in the baseline. Never
  copy secrets, dependencies, generated runtime data, or the entire repository;
- `result.md`: final outcome, changed-file list, acceptance results, checks,
  unresolved risks, and recovery status;
- `result.diff`: a reviewable diff of this run's changes, excluding unrelated
  user changes and secrets. Include added and removed files; describe binary
  changes without copying sensitive contents.

Put command output needed for diagnosis in files beneath the run directory,
not in other temporary locations. Keep artifacts concise and redact sensitive
values. Existing artifacts in other locations are not part of a new run and
must not be moved or rewritten as a side effect.

## Workflow

### 1. Inspect the worktree and define the objective

Start with `git status --short --branch` and inspect relevant repository
instructions (`AGENTS.md` and applicable skill or contributor guidance). Treat
the status output and existing diffs as a safety boundary: identify changes
that predate this run and do not attribute them to this work. If repository
metadata is unavailable, state that limitation and use read-only inspection;
never reset or clean files to obtain a baseline.

Create the run directory and `objective.md`. Define observable pass/fail
acceptance criteria. Ask a focused question only when a required behavior,
scope boundary, or material design choice cannot be inferred safely. Continue
independent inspection while waiting when possible. The user's clear request
authorizes implementation within that scope; do not impose a separate plan
approval step. Seek approval before actions that are destructive, externally
visible, security-sensitive, or materially outside that authorization.

### 2. Inspect the scaffold, harness, and baseline

Study the system broadly enough to understand where the requested behavior
belongs, then trace the relevant behavior through its actual components. Inspect
the repository structure, entry points, initialization and shutdown, agent or
task lifecycle, skill/tool/config discovery and invocation, state and data
flows, interfaces, error handling, trust boundaries, dependencies, and
compatibility constraints as relevant. Find the existing tests, fixtures,
linters, type checks, build commands, and runtime assumptions; use project
documentation and configuration as evidence. Do not assume a framework, test
command, or architecture that has not been observed.

Create `architecture.md` as a useful, evidence-based reference for the
components and harness relevant to this objective. Mark assumptions and
unknowns. In `current_status.md`, separate:

- **Evidence:** existing behavior, governing files/symbols, relevant tests,
  initial Git state, and baseline check results;
- **Changes needed:** component-level changes and their rationale;
- **Constraints:** compatibility, dependencies, migration, permissions, and
  material risks.

Run the smallest useful baseline check when feasible and record its exact
command and outcome. Do not attribute pre-existing failures to this work.
Before editing, copy each in-scope file to `baseline/` while preserving its
relative path and record its initial status. For each intended new file, record
that it was absent. Exclude secrets, local credentials, caches, databases,
virtual environments, and generated/runtime data.

### 3. Plan a bounded implementation

Create `plan.md` with, in order:

1. prerequisites and dependency/version changes, or `None`;
2. target files/components and the expected behavior;
3. ordered implementation steps, including scaffold/harness integration where
   needed;
4. focused tests and broader checks with explicit pass criteria;
5. compatibility and rollback notes, stop conditions, and out-of-scope files.

Keep the plan tied to the user's outcome. Update it and `objective.md` if new
evidence materially changes scope. Pause for user input only when the changed
scope cannot safely be inferred or requires additional authorization.

### 4. Implement in the intended project locations

Modify the real target files in the repository, following local conventions.
This may include agents, skills, tools, prompts, integrations, configuration,
tests, documentation, or application code when they are relevant to the
approved objective. Update callers, schemas, registries, and documentation
needed to make the behavior work end to end. Do not create a parallel scaffold
or leave the implementation only in a clone, patch, or plan.

Prefer small, reviewable changes. Add or update focused tests for changed
behavior when the project has a suitable test harness. Do not make unrelated
cleanup changes. If implementation exposes a material design or scope change,
pause that dependent work, record the evidence, and get the needed user input
before continuing.

### 5. Review, verify, and recover safely

Review the complete change against the pre-run status and `baseline/`. Check
tracked and untracked files, unintended scope, integration points, regressions,
compatibility, secrets, and generated/environment-specific files. Use Git
status and scoped diffs when available, while excluding pre-existing changes
from the run's report and `result.diff`.

Run focused checks first, then broader repository checks when relevant and
feasible. Use the repository's established environment and commands; do not
install packages, contact external services, or expose network listeners unless
the request and project setup authorize it. Keep outputs in the run directory.
For each acceptance criterion, record `PASS`, `FAIL`, or `NOT RUN`, plus the
supporting command or evidence. Never describe a skipped check as passing.

If a check fails, diagnose whether this run caused the failure. Fix only
evolution-related causes and repeat the relevant checks, for at most three
review/fix rounds. Stop sooner for an unsafe design, missing required
credentials/service, unresolved ambiguity, or risk of damaging unrelated work.
If the requested outcome cannot be completed or verified, preserve the
diagnostic record and roll back this run's changes when they are not useful or
safe to leave in place. Restore only files changed by this run and only when
their current contents still match the run's last known version; if a concurrent
edit is detected, do not overwrite it—preserve the file and report the conflict.
Never roll back pre-existing user changes. Record every recovery action and
remaining partial change in `current_status.md` and `result.md`.

### 6. Deliver a truthful handoff

Create `result.diff` from the run's baseline and final files (or a carefully
scoped Git diff plus filesystem comparisons for added/removed files). Do not
include unrelated changes, secrets, or the run directory's own workflow files
as implementation changes. Do not claim the diff is directly applicable as a
patch unless that has been verified. If no implementation change is
appropriate, explain why in `result.md`; do not create a success-shaped empty
diff.

In `result.md`, state the outcome, implementation paths, changed-file list,
acceptance criteria and results, exact checks, failures or skipped work,
unresolved risks, and rollback status. Finish with a concise handoff naming the
run directory, what changed, verification status, and any blocker. Completion
requires the requested implementation and all required acceptance criteria;
otherwise report the work as incomplete.
