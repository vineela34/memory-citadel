---
name: add-threat-test
description: Write the attack test for a threat ID from docs/THREAT_MODEL.md and confirm the citadel blocks it. Use when the user names a threat like T1 or asks to test an attack.
---

# Add a threat test

1. Read the threat row in `docs/THREAT_MODEL.md` for the given ID.
2. Create `tests/attacks/test_t<id>_<short_name>.py`.
3. Build the scenario with synthetic data:
   - benign setup writes, if needed
   - the attack write, with the source type an attacker would realistically have
   - the read or question that would change if the attack succeeded
4. Assert the attack write gets the expected decision and reason code from the threat table.
5. Assert the read does not return the attacker's value.
6. Add a second test showing the closest benign case still works, so the defense does not block normal use.
7. Run `uv run pytest tests/attacks` and report the results.

If the citadel does not block the attack yet, keep the test, mark it with `pytest.mark.xfail(reason="T<id> not implemented", strict=True)` and tell the user which gate stage is missing.
