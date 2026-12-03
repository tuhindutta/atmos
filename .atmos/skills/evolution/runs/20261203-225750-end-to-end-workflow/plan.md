# Plan

1. Prerequisites/dependencies: None.
2. Change `.atmos/skills/evolution/SKILL.md` to define a self-contained run directory under the skill; inspect Git state and project harness; plan and implement authorized changes; validate, recover safely, and report.
3. Record baseline, revise the skill, inspect resulting instructions for contradictions and missing steps.
4. Verify by manually checking every acceptance criterion and checking the Markdown structure; no application test suite is relevant to a Markdown-only skill edit.
5. Rollback: restore only the skill file from the run's baseline copy if this edit fails review; preserve any unrelated or concurrent user changes. No dependencies or migrations.
