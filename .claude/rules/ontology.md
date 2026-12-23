---
paths:
  - "**/*.ttl"
---
# Ontology and SHACL rules

- Turtle syntax. Declare every prefix at the top of each file.
- Namespace `cit:` is `https://github.com/vineela34/memory-citadel/ns#`. Reuse `prov:`, `xsd:`, `rdfs:`, `owl:` and `sh:` terms where they fit.
- Every class and property has `rdfs:label` and `rdfs:comment`.
- Every SHACL constraint has `sh:message` starting with a reason code in capitals, for example `PRED_UNKNOWN: predicate is not declared`.
- Keep reason codes in sync with `docs/ONTOLOGY.md`.
- SHACL is for declarative structure and logic checks. Trust ranks and conflict resolution live in Python.
- After editing, run `uv run pytest tests/ontology`.
