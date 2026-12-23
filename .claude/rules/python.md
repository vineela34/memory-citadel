---
paths:
  - "src/**/*.py"
---
# Python source rules

- Python 3.13. Type hints on every function, including return types. Code must pass `uv run pyright` in strict mode.
- Standard library only: never import a third-party package.
- Use frozen dataclasses that check their own fields for data that crosses module boundaries: `Claim`, `Provenance`, `WriteResult`, `Memory`.
- Use `enum.StrEnum` for statuses, source types and reason codes. No magic strings.
- Time comes from an injected `Clock` protocol. Never call `datetime.now()` in logic. All datetimes are timezone-aware UTC.
- Code under `src/memory_citadel/gate/` must be pure and deterministic: no network, no LLM, no randomness, no reading the clock directly.
- Functions are small and named after the decision they make, for example `resolve_conflict` or `rank_for_derived_claim`.
- Raise specific exceptions defined in `memory_citadel/errors.py`. Never use bare `except`.
- No `print` in library code. `cli.py` and `scripts/` may print user-facing output.
- Predicate policies come from `predicates.toml` through `Registry`. Never hard-code a predicate rule in the gate.
- Docstrings on public functions: one line on what it decides, then the reason codes it can return.
