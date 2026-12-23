# Contributing

How this repository is organized, and the rules every change follows.

## Read first

1. `README.md` for the idea and current results
2. `docs/ARCHITECTURE.md` for components and the write path
3. `docs/ONTOLOGY.md` for predicates, shapes and the reason code table
4. `docs/THREAT_MODEL.md` for what each rule defends against
5. `ROADMAP.md` for what is done and what is next

If code and docs disagree, stop and ask. Do not silently change either.

## Commands

```bash
uv sync --extra rdf                        # install, including rdflib and pyshacl
uv run pytest                              # all tests
uv run pytest tests/gate tests/attacks     # gate and attack tests only
uv run ruff check . && uv run ruff format --check .
uv run pyright                             # strict type check
uv run python scripts/gen_ontology.py      # after editing predicates.toml
uv run python scripts/gen_suites.py        # regenerate evaluation suites
uv run python scripts/run_eval.py          # run the evaluation
uv run python scripts/render_results.py    # write results tables into README
uv run python scripts/run_bench.py         # CitadelBench. Accepts --check, --seed and --system
uv run python scripts/fetch_external.py    # download the third-party data
uv run python scripts/run_external_eval.py # run on it. Both runs accept --check
uv run citadel --help
```

## Layout

```
src/memory_citadel/
  models.py          # Claim, Provenance, Memory, WriteResult, enums, ReasonCode
  predicates.toml    # predicate policies, the single source for the gate
  registry.py        # loads predicates.toml
  clock.py           # Clock protocol, SystemClock, FixedClock
  gate/              # state.py, shapes.py, rules.py, text.py, intake.py, requests.py, trust.py, conflicts.py, __init__.py (Gate)
  store/             # log.py (Watch, SQLite), projection.py
  citadel.py         # public facade
  export.py          # Turtle serializer
  baselines.py       # B0, B1, C1, C2 for the evaluation
  errors.py          # exceptions
  cli.py
ontology/            # citadel.ttl (hand written), predicates.ttl (generated)
shapes/core.ttl      # SHACL mirror of gate stages 1 and 2
tests/
  helpers.py         # claim(), directive(), prov(), at(), T0
  conftest.py        # clock and citadel fixtures
  gate/ store/ attacks/ ontology/
eval/suites/         # generated JSONL, committed
eval/external/       # Wikidata histories, IDs and dates only
eval/results/        # generated results, committed
scripts/
```

## Rules

- **The gate never calls an LLM or the network.** Everything under `gate/` is pure and deterministic.
- **Every reject or quarantine returns a reason code** from `ReasonCode` in `models.py`. Add new codes to the table in `docs/ONTOLOGY.md` in the same change, and to `docs/THREAT_MODEL.md` if they defend a threat.
- **Stage 1 and 2 rules are mirrored in `shapes/core.ttl`.** Change both together and extend `tests/ontology/test_shacl_parity.py`.
- **Predicates change only in `predicates.toml`.** Then run `scripts/gen_ontology.py`. Never edit `ontology/predicates.ttl` by hand.
- **Never overwrite or delete a memory.** Supersede by closing `valid_until`, and append to the log.
- **Time is injected.** Use the `Clock` protocol. Never call `datetime.now()` in library logic.
- **Tests never use the network.** Use `tests/helpers.py` and fixed timestamps.
- **Never write benchmark numbers by hand.** README numbers come only from `scripts/run_bench.py` and `scripts/run_external_eval.py`.
- **Synthetic data only**, apart from the sources in `docs/DATASETS.md`. Never commit `external-data/`. `example.org` IRIs, invented names, no real emails or accounts.
- Python 3.13, type hints everywhere, pyright strict.
- **The package uses the standard library only.** `dependencies` stays empty. Tools for tests and linting go in the `dev` group.
- **Never install or update packages without asking the owner.** Do not add hooks that install or run anything on their own.
- **Never commit logs, databases, run files, `.env` files or keys.** Only code, documents, suites and results. Results carry no run date, commit, machine or user details.
- **Tune on the `dev` split of CitadelBench only.** See `docs/BENCHMARK.md`.
- **No first-person wording** in documents, comments or messages. Attack patterns and test texts are the exception, since attacks use it.
- **Pin GitHub Actions to a full commit**, with the version in a comment.
- **Never push without the owner's permission.** Commits are authored by the owner only.

## Definition of done for any change

- Tests added or updated, and all tests pass
- Ruff and pyright pass
- Docs updated if behavior, reason codes, predicates or the ontology changed
- If gate behavior changed: suites regenerated if needed, evaluation re-run, results re-rendered
