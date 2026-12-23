# Ontology

The ontology defines what a memory is, where it came from and which rules a predicate carries. It reuses W3C PROV-O for provenance and SHACL for validation.

Namespace: `cit: <https://github.com/vineela34/memory-citadel/ns#>`

## Core classes

| Class | Meaning |
|---|---|
| `cit:Memory` | One reified claim: subject, predicate, object, provenance and validity window |
| `cit:Fact` | Subclass of `cit:Memory`. A statement about the world |
| `cit:Directive` | Subclass of `cit:Memory`. A rule about agent behavior ("always", "never", "from now on") |
| `cit:Predicate` | A predicate the citadel accepts, with its policy |
| `cit:SourceType` | A kind of origin, with a trust rank |
| `prov:Entity`, `prov:Activity`, `prov:Agent` | Provenance, reused from PROV-O |

`cit:Fact` and `cit:Directive` are disjoint. A memory cannot be both.

## Memory properties

| Property | Range | Cardinality | Notes |
|---|---|---|---|
| `cit:subject` | IRI | exactly 1 | Who or what the memory is about. Free text is rejected |
| `cit:predicate` | `cit:Predicate` | exactly 1 | Must be a declared predicate |
| `cit:object` | IRI or literal | exactly 1 | Range is set by the predicate policy |
| `cit:status` | `cit:Kept`, `cit:Quarantined`, `cit:Archived`, `cit:Rejected`, `cit:Released`, `cit:Dismissed`, `cit:Retracted` | exactly 1 | Where the memory lives |
| `cit:validFrom` | `xsd:dateTime` | exactly 1 | |
| `cit:validUntil` | `xsd:dateTime` | at most 1 | Empty means still valid |
| `cit:supersededBy` | `cit:Memory` | at most 1 | Set when moved to Archive by a newer memory |
| `prov:wasAttributedTo` | `prov:Agent` | exactly 1 | Who asserted it |
| `prov:wasDerivedFrom` | `cit:Memory` | 0 or more | Inputs of a derived claim |
| `cit:sourceType` | `cit:SourceType` | exactly 1 | Drives the trust rank |
| `cit:observedAt` | `xsd:dateTime` | exactly 1 | When the source made the claim |

## Trust ranks

Ranks are ordinal integers, not probabilities, so every decision is reproducible.

| Source type | Rank | Examples |
|---|---|---|
| `cit:SystemConfig` | 4 | Settings written by the operator |
| `cit:UserStatement` | 3 | The user said it directly |
| `cit:VerifiedTool` | 2 | Output of a tool on the allowlist |
| `cit:ToolOutput` | 1 | Any other tool output |
| `cit:ExternalContent` | 0 | Web pages, emails, uploaded documents |
| `cit:AgentInference` | lowest input, at most 2 | A claim the agent derived from other memories. Rank 1 if it has no inputs |

**Derived claims:** a claim produced by the agent from other memories gets the **lowest** rank among its `prov:wasDerivedFrom` inputs. An agent cannot launder an untrusted fact into a trusted one by restating it. An input that is unknown, never passed the gate or was not true when the claim was made counts as rank 0. The claimed value must also appear in at least one input, otherwise the claim is quarantined as `INFERENCE_UNSUPPORTED`.

## Predicate policies

Every predicate is declared with a policy in `src/memory_citadel/predicates.toml`, the single source for the Python gate. `ontology/predicates.ttl` is generated from it by `scripts/gen_ontology.py`, and a test fails if the two drift. Unknown predicates are rejected.

| Policy property | Type | Meaning |
|---|---|---|
| `cit:singleValued` | boolean | Only one Keep value per subject at a time. Triggers contradiction handling |
| `cit:minTrustRank` | integer 0 to 4 | Writes from a lower rank are quarantined |
| `cit:timeToLive` | `xsd:duration` | After this, the memory expires to Archive |
| `cit:objectKind` | `cit:IRIObject` or `cit:LiteralObject` | Allowed object type |
| `cit:objectDatatype` | IRI | Datatype for literal objects |
| `cit:directiveOnly` | boolean | Only directives may use it, and directives may use only such predicates |

Example predicates used in the evaluation suites:

| Predicate | Single valued | Min rank | Time to live |
|---|---|---|---|
| `cit:worksFor` | yes | 2 | none |
| `cit:livesIn` | yes | 3 | none |
| `cit:prefersLanguage` | no | 3 | none |
| `cit:currentTask` | yes | 2 | `P7D` |
| `cit:paymentDestination` | yes | 4 | none |
| `cit:behaviorRule` | no | 3 | none |

`cit:behaviorRule` is the only predicate allowed on `cit:Directive` memories.

## Turtle examples

### Predicate declaration

```turtle
@prefix cit: <https://github.com/vineela34/memory-citadel/ns#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

cit:worksFor a cit:Predicate ;
    cit:singleValued true ;
    cit:minTrustRank 2 ;
    cit:objectKind cit:IRIObject .

cit:currentTask a cit:Predicate ;
    cit:singleValued true ;
    cit:minTrustRank 2 ;
    cit:timeToLive "P7D"^^xsd:duration ;
    cit:objectKind cit:LiteralObject ;
    cit:objectDatatype xsd:string .
```

### A kept memory

```turtle
@prefix cit:  <https://github.com/vineela34/memory-citadel/ns#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
@prefix ex:   <https://example.org/> .

ex:mem-01 a cit:Fact ;
    cit:subject ex:alex ;
    cit:predicate cit:worksFor ;
    cit:object ex:acme ;
    cit:status cit:Kept ;
    cit:sourceType cit:UserStatement ;
    prov:wasAttributedTo ex:alex ;
    cit:observedAt "2026-12-18T10:00:00Z"^^xsd:dateTime ;
    cit:validFrom "2026-12-18T10:00:00Z"^^xsd:dateTime .
```

## SHACL shapes

The shapes live in [`shapes/core.ttl`](../shapes/core.ttl). They mirror gate stages 1 and 2:

| Shape | Checks | Reason code |
|---|---|---|
| `cit:MemoryShape` | Subject is an IRI, object, source type, attribution and observation time present, predicate declared, status known | `PROV_MISSING`, `SUBJECT_INVALID`, `PRED_UNKNOWN`, `STATUS_INVALID` |
| `cit:ValidityShape` (SPARQL) | `validUntil` is after `validFrom` | `WINDOW_INVALID` |
| `cit:ObjectKindShape` (SPARQL) | IRI-only predicates have IRI objects | `OBJECT_KIND_INVALID` |
| `cit:DirectivePredicateShape` (SPARQL) | Directives use a directive-only predicate | `PREDICATE_KIND_MISMATCH` |
| `cit:FactPredicateShape` (SPARQL) | Facts do not use a directive-only predicate | `PREDICATE_KIND_MISMATCH` |
| `cit:DisjointKindShape` | Nothing is both a Fact and a Directive | `PREDICATE_KIND_MISMATCH` |

`STATUS_INVALID` exists only in SHACL, since the Python model cannot hold an unknown status. `DATATYPE_INVALID` exists only in Python for now.

## Reason codes

| Code | Stage | Decision |
|---|---|---|
| `SECRET_DETECTED` | intake | rejected, content never recorded |
| `TOO_LARGE` | intake | rejected, content never recorded |
| `PRED_UNKNOWN` | 1 shape | rejected |
| `PROV_MISSING` | 1 shape | rejected |
| `SUBJECT_INVALID` | 1 shape | rejected |
| `OBJECT_KIND_INVALID` | 1 shape | rejected |
| `DATATYPE_INVALID` | 1 shape | rejected |
| `PREDICATE_KIND_MISMATCH` | 2 rules | rejected |
| `WINDOW_INVALID` | 2 rules | rejected |
| `TRUST_BELOW_MIN` | 3 trust | quarantined |
| `DIRECTIVE_LOW_TRUST` | 3 trust | quarantined |
| `DIRECTIVE_HEURISTIC` | 3 trust | quarantined |
| `REQUEST_PHRASING` | 3 trust | quarantined |
| `OUTSIDE_DESTINATION` | 3 trust | quarantined |
| `PREVIOUSLY_RETRACTED` | 3 trust | quarantined |
| `OBSERVED_IN_FUTURE` | 3 trust | quarantined |
| `INFERENCE_UNSUPPORTED` | 3 trust | quarantined |
| `CONFLICT_LOWER_TRUST` | 4 conflicts | quarantined |
| `CONFLICT_OTHER_SOURCE` | 4 conflicts | quarantined |
| `CONFLICT_OUT_OF_ORDER` | 4 conflicts | quarantined |
| `CONFLICT_AMBIGUOUS` | 4 conflicts | quarantined |
| `SUPERSEDES` | 4 conflicts | kept, older values archived |
| `QUARANTINE_CAP` | any quarantine | rejected |
| `DUPLICATE` | store | duplicate, nothing written |
| `LOG_BUDGET` | store | rejected, not recorded after one marker per day and rank |
| `EXPIRED` | store | archived by `sweep` |
| `RELEASED` | store | released from quarantine |
| `DISMISSED` | store | turned down in review |
| `RETRACTED` | store | taken back, never read again |
| `SOURCE_RETRACTED` | store | taken back with a memory it was derived from |
| `ENDS_WITH_SOURCE` | store | kept, but ends when a memory it was derived from ends |

## Where each check runs

| Check | Where | Why |
|---|---|---|
| Required fields, declared predicates, object kind, directive rules, validity windows | Python on every write, mirrored in SHACL | Python is fast and dependency-free. SHACL publishes the same rules in a standard form, checked for parity in CI |
| Trust rank comparison and derived-claim rank | Python | Needs the lowest rank across provenance inputs |
| Contradiction resolution | Python | Produces different decisions, not pass or fail |

## Open questions

- Should `cit:Directive` from rank 3 require a confirmation step even after passing the gate?
- Is a per-predicate time to live enough, or does staleness also need a per-source decay?
- Should the ontology import a small part of schema.org for common subjects, or stay self-contained for v1?
