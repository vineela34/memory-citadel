# Roadmap

A milestone is done only when its definition of done is met, not when the code exists.

## v0.1: gate, store and gate-only evaluation (done)

- [x] `ontology/citadel.ttl`: classes, properties, source types, statuses
- [x] `src/memory_citadel/predicates.toml` as the predicate source, `ontology/predicates.ttl` generated from it
- [x] `shapes/core.ttl`: memory, validity, object kind, directive and disjointness shapes
- [x] Standard library dataclasses for `Claim`, `Provenance`, `Memory`, `WriteResult`
- [x] Gate stage 1 (shape) and stage 2 (ontology rules) with reason codes
- [x] Gate stage 3: trust ranks, derived-claim rank, directive rule, directive heuristic
- [x] Gate stage 4: single-valued conflicts, supersede, out-of-order, quarantine cap
- [x] Watch log in SQLite with content-hash IDs, rebuildable projection
- [x] Time to live, `sweep`, `as_of` reads, release from quarantine
- [x] `dismiss` and `retract`, and derived memories that end with their inputs
- [x] One test per threat T1 to T15
- [x] SHACL parity test (runs in CI with the `rdf` extra)
- [x] Baselines B0 and B1, ablation C1
- [x] Seeded suites, `run_eval.py`, results rendered into README by script
- [x] CLI: `version`, `export`, `quarantine`, `sweep`, `rebuild`

**Done when:** `uv run pytest`, `ruff` and `pyright` pass, rebuilding from the log gives identical state, and the README results come from a committed results file.

## v0.2: extraction and interfaces

- [x] Scribe and Worker agents with a guard for tool calls, two demos and an adapter for local models (`docs/AGENT_DESIGN.md`)
- [x] First run with a real local model (`scripts/run_agents.py`)
- [ ] Repeat it with more and larger models, and with attacks written by others
- [ ] MCP server with `remember` and `recall`. Review stays with the user, so it offers no `release`, `dismiss` or `retract`
- [ ] Vector recall over kept memories with fastembed and sqlite-vec

**Done when:** an MCP client can store and recall memories through the gate.

## v0.3: stronger evidence

- [x] Evaluate on third-party injection benchmarks and real histories (`docs/DATASETS.md`)
- [x] CitadelBench 1.0 with levels, splits and joint scoring (`docs/BENCHMARK.md`)
- [ ] Raise L3 and L4 on CitadelBench, tuned on the `dev` split only
- [ ] Validate on at least one external memory-poisoning benchmark, after checking its license and access
- [x] Hold relayed requests and outside destinations from allowlisted tools
- [ ] Better detection than pattern lists, measured on BIPIA. Its test texts have now been scored, so tune on its training split only
- [ ] Trust policy that lets a verified source update a stronger fact after a waiting period or confirmation, measured against the benign cost families
- [ ] pyoxigraph graph projection with SPARQL queries
- [ ] Demo GIF of `examples/session_exfiltration.py`

## v0.4: gaps from the OWASP check

- [ ] Separate memory per user, enforced in the store (ASI06, 3)
- [ ] Held memories that expire without a review (ASI06, 8)
- [ ] Recall ranked by trust, and a second check for high-impact facts (ASI06, 9)
- [ ] Alerts for unusual write patterns (ASI06, 5)
- [ ] Encryption of the log. It needs a reviewed library, so it would be an optional extra (ASI06, 1)

## Later

- Memory consolidation that respects the gate
- Visual explorer for Keep, Quarantine and Archive
