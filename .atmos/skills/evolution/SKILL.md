---
name: evolution
description: Evolve Atmos through a measurable, isolated workflow with all run artifacts in a consistently named directory.
---

# Atmos evolution

Use this skill when the user asks to improve, extend, redesign, or evaluate
Atmos itself. Classify the work as one or more of cognitive (reasoning and
planning), capability (tools, skills, agents, integrations), architectural
(orchestration, state, memory, lifecycle), or performance (measured execution
quality, latency, or resource use).

## Non-negotiable rules

- Put every artifact for an evolution—including the implementation clone,
  notes, baseline snapshot, test results, and diff—inside its run directory
  under `.atmos/evolutions/`.
- The only Git command permitted is `git clone`, used to create the isolated
  implementation clone. Do not run any other Git command or use Git
  integrations for status, history, diff, staging, commits, branches, remotes,
  worktrees, patch application, or cleanup.
- Never modify implementation files in the primary repository. Do not commit,
  push, merge, or apply changes back to it.
- Preserve secrets. Never copy `.env` or credentials into the clone, print
  secret values, or include them in artifacts.
- Base conclusions on inspected code and reproducible checks. Distinguish
  evidence from assumptions and proposals; do not claim unmeasured improvement.

## Run directory and naming

Create one unique run directory for each evolution:

`.atmos/evolutions/YYYYMMDD-HHMMSS-<short-kebab-case-slug>/`

Use local time and a short slug describing the objective. If the path already
exists, append `-2`, `-3`, and so on; never reuse an existing run directory.
All workflow files and subdirectories belong inside this directory.

## Workflow

### 1. Define the objective and baseline

Create `objective.md` in the run directory with:

- the request, evolution type(s), and in-scope/out-of-scope behavior;
- measurable acceptance criteria and how each will be verified;
- baseline evidence, or why a baseline cannot be established;
- the source repository path and exact `git clone` command planned.

Prefer observable pass/fail scenarios and specific checks. For performance
work, record the measurement method and baseline result. Ask a focused
clarifying question only when scope, expected behavior, or a material design
choice cannot be resolved from the request and repository.

Inspect the primary repository read-only to understand relevant code, tests,
configuration, and available validation commands. Do not use Git commands to
inspect repository metadata or state. A local `git clone` omits uncommitted
changes; if the request depends on changes that may not be in the clone, ask
the user how to proceed rather than trying to inspect Git state.

Run the smallest relevant baseline check and record the exact command and
outcome in `current_status.md`. Do not attribute a pre-existing failure to the
requested evolution.

### 2. Assess and plan

Inspect only code and configuration relevant to the objective. In
`current_status.md`, separate:

- **Evidence:** current behavior, governing components, relevant tests, and
  baseline results;
- **Changes needed:** proposed component-level changes and rationale;
- **Constraints:** dependencies, compatibility, migration, and material risks.

Create `plan.md` containing, in order:

1. prerequisites and dependency/version changes, or `None`;
2. files/components to change and expected behavior;
3. ordered implementation steps;
4. targeted tests and broader checks with explicit pass criteria;
5. compatibility/rollback notes, stop conditions, and out-of-scope files.

Keep the plan executable and limited to the requested outcome. Present
`objective.md` and `plan.md` to the user. Wait for explicit approval before
cloning or modifying implementation files. If scope materially changes, update
the artifacts and obtain approval again.

### 3. Clone the implementation

After approval, create the clone at
`<run-directory>/implementation/`. Clone the primary repository being evolved;
do not assume an upstream URL or default branch. The only permitted Git
operation is this clone command:

```bash
git clone --no-hardlinks <primary-repository-path> <run-directory>/implementation
```

Record the source path, exact command, and clone outcome in
`current_status.md`. Do not inspect or manipulate the clone with any other Git
command. If cloning fails or the source cannot be cloned, report the exact
blocker and stop; do not try alternate Git operations.

Before implementation, create a filesystem baseline snapshot at
`<run-directory>/baseline/` from the clone, excluding `.git`, `.env`, and
`.env.*`. Keep the snapshot outside the `implementation/` directory. Do not
copy credentials or local-only configuration.

### 4. Implement

Implement only the approved plan in `implementation/`. For a small,
well-bounded change, work directly; delegate only substantial work that can be
given a self-contained objective. Follow repository conventions and add
focused tests for behavior changed by the evolution.

Do not broaden scope to fix unrelated issues. If evidence requires a material
plan change, stop, update the plan, and get approval before proceeding.

### 5. Review and verify

Review changes by comparing the filesystem baseline snapshot with
`implementation/`; do not use Git diff or other Git operations. Inspect added,
modified, and removed files, including untracked files. Check for regressions,
unintended scope, compatibility issues, secrets, and environment-specific
files.

Run targeted checks first, then broader project checks when targeted checks
pass and repository conventions warrant them. Record a pass/fail result and
supporting command or evidence for every acceptance criterion. If a check
fails, diagnose and fix only evolution-related causes; allow at most three
review/fix rounds. Stop sooner for a fundamental design issue, missing
credentials/service, or unresolved ambiguity, and report it plainly.

Start a local process only when required to verify an acceptance criterion.
Use the repository's established command, bind to `127.0.0.1` by default, do
not expose services externally without explicit authorization, and stop
verification processes when checks are complete.

### 6. Deliver the result

Create these artifacts inside the run directory:

- `result.diff`: recursive unified filesystem diff between `baseline/` and
  `implementation/`, excluding `.git`, `.env`, and `.env.*`;
- `result.md`: outcome, implementation path, changed-file list, acceptance
  criteria and results, exact checks run, unresolved risks/blockers, and the
  path to `result.diff`.

Use filesystem comparison tools, not Git, to generate the changed-file list
and diff. A text diff may identify binary-file changes without containing
their contents; the complete implementation clone is the source of truth for
those files. Do not claim that `result.diff` is directly applicable as a Git
patch.

If no code change is appropriate, explain why in `result.md` and do not create
a success-shaped empty diff. Finish with a concise handoff naming the run
directory, outcome, verification status, and any blocker. Do not claim
completion for failed or skipped acceptance criteria.
