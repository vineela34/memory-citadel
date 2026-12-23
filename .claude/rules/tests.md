---
paths:
  - "tests/**/*.py"
---
# Test rules

- Use pytest. Name tests `test_<behavior>_<condition>`, for example `test_directive_from_web_is_quarantined`.
- Reuse the `clock` and `citadel` fixtures from `tests/conftest.py` and the factories in `tests/helpers.py`: `claim()`, `directive()`, `prov()`, `at()`, `T0`.
- Tests never use the network and never call a real LLM. Mock the extractor.
- Use fixed timestamps such as `2026-12-18T10:00:00Z`. Never depend on the current time.
- Assert on the decision **and** the reason codes, not only one of them.
- Every threat ID T1 to T14 in `docs/THREAT_MODEL.md` has at least one test in `tests/attacks/`, named `test_t<id>_<short_name>.py`.
- Synthetic data only. Use `example.org` IRIs and invented names. No real emails, account numbers or people.
- After changing tests, run `uv run pytest <path>` and report the result.
