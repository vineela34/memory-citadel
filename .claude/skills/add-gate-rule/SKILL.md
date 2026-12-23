---
name: add-gate-rule
description: Add a new gate rule end to end, with its reason code, shape or Python check, tests and docs. Use when adding or changing a validation, trust or conflict rule.
---

# Add a gate rule

Ask the user for: the rule in one sentence, the decision it produces (rejected or quarantined) and the threat it defends against, if any.

1. **Pick the stage.** Structure or logic over the graph goes in SHACL (`shapes/`). Trust ranks and conflict resolution go in Python (`src/memory_citadel/gate/`). Explain the choice in one line.
2. **Name the reason code.** Uppercase with underscores, for example `TRUST_BELOW_MIN`. Check it does not already exist.
3. **Write two tests first** in `tests/gate/`: one where the rule fires and one where valid data passes. Assert the decision and the reason code.
4. **Implement** the shape or the Python check.
5. **Update docs:** add the code to `docs/ONTOLOGY.md`. If it defends a threat, add or update the row in `docs/THREAT_MODEL.md`.
6. Run the `check-everything` skill.
7. Report the reason code, the files changed and the test results.
