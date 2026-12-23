# Architecture

This document describes v0.1 as built. Planned components are marked as such.

## Design principles

1. **The gate is deterministic.** No LLM decides whether a memory is kept. Decisions come from rules that can be unit tested.
2. **Every memory has provenance.** A claim without a source, attribution and observation time is rejected.
3. **Nothing is overwritten.** A newer fact supersedes an older one by closing its validity window. History stays queryable.
4. **The log is the source of truth.** State is a projection rebuilt from an append-only event log.
5. **Rules have one source.** Predicate policies live in `src/memory_citadel/predicates.toml`. The Turtle ontology is generated from it.

## Components

```mermaid
flowchart TB
  C["Claim + Provenance<br/>(checked dataclasses)"] --> S1["1. Shape"]
  subgraph Gate
    S1 --> S2["2. Ontology rules"]
    S2 --> S3["3. Trust"]
    S3 --> S4["4. Conflicts"]
  end
  S4 --> LOG["Watch<br/>SQLite event log"]
  LOG --> P["Projection<br/>(in memory, rebuildable)"]
  P --> RD["Read API, as_of"]
  P --> TTL["Turtle export"]
  TTL -.-> SH["SHACL shapes<br/>(parity check in CI)"]
```

| Component | Module | Notes |
|---|---|---|
| Models | `models.py` | `Claim`, `Provenance`, `Memory`, `WriteResult`, enums and reason codes |
| Registry | `registry.py`, `predicates.toml` | Predicate policies: single valued, minimum trust, object kind, datatype, time to live, directive only |
| Gate | `gate/` | One module per stage, plus `state.py` for the read-only view the gate needs |
| Watch log | `store/log.py` | Append-only, hash-chained SQLite table of events: `write`, `expire`, `release`, `dismiss`, `retract`, `refuse`, `action` |
| Projection | `store/projection.py` | State rebuilt by replaying the log. Implements the gate's `StateView` |
| Facade | `citadel.py` | `write`, `read`, `values`, `quarantine`, `release`, `dismiss`, `retract`, `sweep`, `rebuild`, `log_head`, `export_turtle` |
| Export | `export.py` | Turtle serializer using the ontology vocabulary, no RDF library needed |
| Baselines | `baselines.py` | B0, B1, C1, C2 behind one interface for the evaluation |
| CLI | `cli.py` | `citadel version`, `verify`, `export`, `quarantine`, `release`, `dismiss`, `retract`, `sweep`, `rebuild` |
| Agents | `agents/` | Scribe and Worker, the guard for tool calls, and the Crew that runs them. See [AGENT_DESIGN.md](AGENT_DESIGN.md) |
| Clock | `clock.py` | Injected time. `FixedClock` for tests and evaluation |

**Planned:** vector recall (fastembed, sqlite-vec), MCP server, pyoxigraph graph projection.

## Why the gate runs in Python and SHACL is a mirror

Stages 1 and 2 are expressed twice: as Python checks and as SHACL shapes in `shapes/core.ttl`. The Python checks are what run on every write, because they are fast, have no heavy dependencies and return exact reason codes. The SHACL shapes publish the same rules in a standard, tool-independent form. `tests/ontology/test_shacl_parity.py` exports memories to Turtle, validates them with pySHACL and checks that both produce the same reason codes. It runs in CI with the `rdf` extra installed.

Trust ranking and conflict resolution exist only in Python. They compare values across memories and produce different decisions, which does not fit pass or fail validation well.

## Write path

0. **Intake.** Writes that look like they contain a credential (`SECRET_DETECTED`) or exceed a size limit (`TOO_LARGE`) are **refused**. The log gets a `refuse` event with the reasons, source type and rank, never the content or its hash. This runs in every configuration.
1. **Idempotency.** The memory ID is a hash of the claim and its provenance. A write whose ID already exists returns `duplicate` and appends nothing.
2. **Rank.** The trust rank comes from the source type. A claim with `derived_from` inputs gets the lowest rank among them, capped by its own source rank. Inputs that are unknown, never passed the gate or were not true at the observation time count as rank 0. An `AgentInference` without inputs gets rank 1.
3. **Stage 1, shape.** Undeclared predicate, a subject that is not an IRI, blank source or attribution, a literal where an IRI is required, or a wrong datatype: **rejected**.
4. **Stage 2, ontology rules.** A directive on a non-directive predicate or a fact on a directive predicate, or a validity window that ends before it starts: **rejected**.
5. **Stage 3, trust.** Rank below the predicate minimum, any directive below user rank, an observation dated after the citadel's clock (plus `max_clock_skew`, default 0), an inference whose value appears in none of its inputs, or a fact from below user rank whose subject or object matches an instruction pattern, asks for an action (`REQUEST_PHRASING`), or names an email address, link or account in free text (`OUTSIDE_DESTINATION`): **quarantined**. Text is normalized for matching only (`gate/text.py`), so invisible characters, look-alike letters, percent-encoding, underscores and camel case do not hide a pattern.
6. **Stage 4, conflicts.** For single-valued predicates, compared with every differing value that passed the gate and had not ended when the new one was observed, including values with an end date and values already archived by `sweep`:
   - observed earlier than the current value: **quarantined**, `CONFLICT_OUT_OF_ORDER`
   - lower rank: **quarantined**, `CONFLICT_LOWER_TRUST`
   - same rank below user rank, but another source (`attributed_to`): **quarantined**, `CONFLICT_OTHER_SOURCE`
   - same time and same rank: **quarantined**, `CONFLICT_AMBIGUOUS`
   - otherwise **kept**, and the differing values are superseded (`SUPERSEDES`)

   A value equal to the current one corroborates it: kept, nothing superseded.
7. **Quarantine cap.** If a subject and predicate already hold `quarantine_cap` items (default 20) at the same trust rank, a new quarantine becomes **rejected** with `QUARANTINE_CAP`.
8. **Daily budget.** Once `daily_unaccepted_cap` writes (default 1000) that were not kept are recorded for a trust rank on one UTC day, further ones are **rejected** with `LOG_BUDGET`. One marker event is recorded, then nothing until the next day. Writes that are kept are not limited.
9. **Commit.** One `write` event with the memory and the IDs it supersedes is appended in one transaction, then applied to the projection.

## Read path

- `read` and `values` return memories that were kept and true at the given moment, which defaults to the clock's now.
- Superseded memories have `validUntil` set to the start of their successor, so `as_of` reads return the history.
- Predicates with a time to live stop being returned once it has passed. `sweep` records this as an `expire` event with reason `EXPIRED`.
- Quarantined and rejected memories are never returned by reads.

## Release

`release(memory_id, reviewer)` re-submits the claim through the full gate as a `UserStatement` attributed to the reviewer, observed now, and then marks the quarantined memory `Released`. If the new write is refused, the memory stays in quarantine. The gate can still quarantine it, for example if a stronger fact has since arrived.

## Dismiss and retract

- `dismiss(memory_id, by)` turns down a quarantined memory. It stays in the log and frees its place in quarantine.
- `retract(memory_id, by)` takes back a memory that passed the gate, as if it had never been kept. It is not read again, not even with `as_of`. Everything derived from it is retracted too, and a value it had replaced is valid again. Afterwards, sources below user rank cannot add the same value (`PREVIOUSLY_RETRACTED`) unless the user has stated it again.
- Neither erases text. The Watch log keeps every event, so do not treat them as deletion for privacy.
- Both act with the user's authority. Offer them to the user, never to the agent as a tool.

## Derived memories

A derived memory ends no later than the first of its inputs to end, whether that input expires, is replaced or has an end date (`ENDS_WITH_SOURCE`). Repeating an inference therefore cannot keep an expired fact alive. This is strict: with several inputs, the first to end closes the conclusion.

## Storage and recovery

- The Watch log is the only store written directly. `rebuild()` drops the projection and replays the log.
- `tests/store/test_store.py` checks that reopening and rebuilding give identical state.
- **Hash chain.** Each event stores a hash of its content and the previous event's hash. Opening or rebuilding verifies the whole chain and raises `LogIntegrityError` if anything was edited, removed, inserted or reordered.
- **Key.** With `log_key` (32 bytes or more) the hash is an HMAC-SHA256. Without a key, someone who can write to the file can also recompute the chain, so the check only catches careless edits.
- **Head.** `log_head()` returns the last event as `seq:hash`. A log cut short at the end is still a valid chain, so save the head somewhere else and pass it as `expected_head`, or use `citadel verify --expect`.
- **One writer.** If another process has written to the log, the next write raises `LogIntegrityError`. Reopen to continue.
- **Permissions.** The log is readable by its owner only (0600), and so is a data directory the citadel creates (0700). Existing directories are left as they are. This has no effect on Windows.
- Logs from before the hash chain do not open (`LogFormatError`).
- `:memory:` logs are used for tests and the evaluation. `Citadel.open(dir)` stores `watch.sqlite` in a directory.

## Non-goals for v0.1

- Multi-user access control
- Concurrent writers
- Learned or LLM-based trust scoring
- Summarizing or consolidating memories
