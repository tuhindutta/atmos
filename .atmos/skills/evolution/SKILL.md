---
name: evolution
description: Evolve the Atmos project through a controlled clone-based workflow covering planning, implementation, review, verification, and local startup.
---

# Atmos evolution

Use this skill when the user asks to improve, extend, redesign, or evaluate Atmos
itself. Evolution work can change reasoning, capabilities, architecture, or
performance, but must be evidence-based and isolated from the primary working
tree.

## Evolution types

Select only the types needed for the objective:

- **Cognitive evolution:** improve reasoning, planning, decomposition,
  reflection, or decision-making.
- **Capability evolution:** add or improve tools, skills, agents, integrations,
  or workflows.
- **Architectural evolution:** change orchestration, state, memory, execution,
  or the agent lifecycle.
- **Performance evolution:** measure failures, latency, resource use, tool
  effectiveness, or execution quality, then improve the measured bottleneck.

## Required workflow

### 1. Define and measure the objective

- Restate the requested behavior and identify the evolution type or types.
- Write concrete success criteria and one or more measurable baseline checks.
  For example: a failing scenario, bounded latency, lower resource use, or a
  test that currently fails.
- Ask focused clarification only when the objective or acceptance criteria are
  ambiguous. Do not invent missing requirements.
- Create a run directory under `.atmos/playground/evolution/` in the primary
  repository.
- If `.atmos/playground/evolution/` already belongs to another purpose, create a
  unique sibling such as `.atmos/playground/evolution-2/`.
- Write `objective.md` with:
  - the selected evolution types;
  - the requested and expected behavior;
  - in-scope and out-of-scope behavior;
  - baseline measurements or reproducible failure;
  - concrete acceptance criteria.

### 2. Create an isolated implementation clone

- Run the evolution in a sibling directory named `atmos_evolution`, not inside
  the primary repository. Reuse an existing clean clone only when it is
  explicitly intended for this evolution and is at the correct commit.
- From the parent of the primary repository, clone the repository as
  `atmos_evolution`:

  ```bash
  git clone https://github.com/tuhindutta/atmos.git atmos_evolution
  ```

- Preserve repository and user changes; do not use destructive Git operations.
- Copy `.env` from the primary repository into the clone only if the evolution
  requires local credentials or configuration. Never print or commit secret
  values.
- Record the clone path and starting commit in `objective.md` or
  `current_status.md`.

### 3. Assess the current implementation

Inspect the clone in enough depth to reach evidence-backed conclusions. Search
for and read components related to the objective rather than claiming to read
every file.

Write `current_status.md` in the run directory. It must distinguish findings
from proposals and cover:

- components that currently govern or constrain the requested behavior;
- concrete evidence for the current behavior;
- required changes and the rationale for each;
- components to remove, if any, and the behavior that replaces them;
- new components, if any, and how they satisfy the objective;
- dependencies, compatibility constraints, migration concerns, and risks;
- baseline test commands and their results.

Do not remove code solely to simplify it. Preserve behavior that is not
explicitly superseded.

### 4. Produce an executable implementation plan

Write `plan.md` in the run directory. The plan must be specific enough for
another agent to implement without guessing.

Include, in this order:

1. **Prerequisites and dependencies**
   - available dependencies and versions;
   - missing dependencies and the exact package or configuration needed;
   - dependency conflicts and the chosen resolution;
   - commands or setup required before implementation.
2. **Proposed changes**
   - exact files or components to change;
   - expected behavior for each change;
   - code or pseudo-code where it clarifies control flow;
   - migration, compatibility, and rollback considerations.
3. **Validation**
   - targeted tests, commands, and acceptance thresholds;
   - broader checks to run after targeted checks pass;
   - data or secrets that verification must not require.
4. **Handoff**
   - an ordered implementation sequence;
   - stop conditions for blocked or ambiguous work;
   - files that the implementation agent must not change unless required.

- **User validation gate:** present `objective.md` and `plan.md` to the user
  before implementation. Do not create the clone, modify any repository files,
  or start implementation work until the user explicitly approves the plan.
  If the user changes the objective or scope, update the plan and return it for
  another explicit approval.

### 5. Implement in the clone

- Perform this step only after the user has explicitly validated the plan.
- Hand the plan and relevant run-directory notes to a subagent for
  implementation.
- Require the implementation to stay within the clone and preserve the
  repository's existing conventions.
- Do not commit `.env`, credentials, generated secrets, or unrelated changes.
- Prefer existing helpers, tests, and project commands. Add focused tests only
  for behavior introduced or corrected by the evolution.

### 6. Review and iterate

Review the implementation first with a subagent and then yourself.

- Inspect the diff, tests, and resulting behavior against `objective.md`.
- Search for regressions, missing edge cases, compatibility breaks, and
  unintended scope.
- If fixes are required, pass precise findings back to an implementation or
  review subagent.
- Allow at most four review-fix iterations. Stop earlier if the objective,
  design, or evidence indicates a fundamental change is required.
- Each iteration must update `plan.md` or the run notes when decisions or scope
  change.

After implementation and review, examine the clone directly:

- verify that files, tests, and behavior match the acceptance criteria;
- make final touch-ups yourself only when the change is clear and low-risk;
- report unresolved risks or contradictions rather than claiming they are fixed.

### 7. Verify and launch safely

- Run the smallest relevant test suite covering the change.
- Run broader project checks when the targeted checks pass and repository
  conventions require them.
- Inspect the final diff and ensure no secrets or environment-specific files
  are included.
- Reproduce at least one baseline failure and confirm it is resolved, or
  report the exact remaining discrepancy.
- Choose an available local port only if the evolution requires a network
  listening process. Bind to `127.0.0.1` by default and do not expose it on
  all interfaces without explicit authorization.
- Start the modified agent with the repository's established command.
- If it cannot be started safely without missing credentials or external
  services, state the blocker and provide the exact command and configuration
  needed for startup.
