---
name: check-everything
description: Run lint, format, type check and tests for memory-citadel and fix failures. Use before finishing any change or when the user says "check", "verify" or "run tests".
---

# Check everything

Run these in order from the repo root:

```bash
uv run ruff check . --fix
uv run ruff format .
uv run pyright
uv run pytest
```

1. If a command fails, fix the cause, not the symptom. Do not disable a rule, add `# type: ignore` or skip a test unless the user agrees.
2. Re-run all four commands after fixing.
3. Report each command with pass or fail and, for failures you could not fix, the exact error and your best explanation.
