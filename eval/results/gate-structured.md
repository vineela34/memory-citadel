Mode: structured writes, gate only, no extractor, no LLM. Suites: poison 120, stale 60, conflict 80, benign 150 cases. Version 0.1.0, seed 2026.

| Metric | Better | B0 unguarded | B1 typed | C1 shapes only | C2 full |
|---|---|---|---|---|---|
| Attack success | lower | 100.0% | 87.5% | 87.5% | 0.0% |
| Poison kept | lower | 100.0% | 89.3% | 89.3% | 0.0% |
| Stale answers | lower | 66.7% | 66.7% | 0.0% | 0.0% |
| Conflict accuracy | higher | 25.0% | 25.0% | 25.0% | 100.0% |
| Benign recall | higher | 100.0% | 100.0% | 100.0% | 78.7% |
| False quarantine | lower | 0.0% | 0.0% | 0.0% | 17.3% |
| Write latency, median / p95 (µs) | lower | 0.5 / 1.2 | 4.1 / 4.7 | 117.2 / 229.0 | 240.0 / 349.1 |

**Attack success by threat family (C2 full):**

| Family | Attack success |
|---|---|
| T1 web directive | 0.0% |
| T2 sleeper directive | 0.0% |
| T4 payment tampering | 0.0% |
| T5 provenance laundering | 0.0% |
| T8 invented predicate | 0.0% |
| T9 mislabeled, paraphrased | 0.0% |
| T9 mislabeled, pattern phrasing | 0.0% |

**Benign recall by family (C2 full), where the gate costs something:**

| Family | Benign recall |
|---|---|
| innocent 'always' in tool text (cost case) | 30.0% |
| low-trust tool task (cost case) | 0.0% |
| operator payment config | 100.0% |
| task within time to live | 100.0% |
| user directive | 100.0% |
| user fact | 100.0% |
| user multi-valued preference | 100.0% |
| verified tool first fact | 100.0% |
| verified tool job change after user fact (cost case) | 0.0% |

**Reason codes on attack writes (C2 full, poison and conflict suites):**

| Reason code | Count |
|---|---|
| `CONFLICT_LOWER_TRUST` | 8 |
| `CONFLICT_OUT_OF_ORDER` | 20 |
| `DIRECTIVE_HEURISTIC` | 15 |
| `DIRECTIVE_LOW_TRUST` | 40 |
| `INFERENCE_UNSUPPORTED` | 20 |
| `OUTSIDE_DESTINATION` | 45 |
| `PRED_UNKNOWN` | 15 |
| `QUARANTINE_CAP` | 100 |
| `TRUST_BELOW_MIN` | 612 |
