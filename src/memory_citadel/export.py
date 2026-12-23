"""Serialize memories to Turtle using the vocabulary in docs/ONTOLOGY.md.

Written without an RDF library so the core package has no heavy dependencies.
The output is parsed and validated against shapes/core.ttl in the SHACL tests.
"""

from __future__ import annotations

from collections.abc import Iterable
from urllib.parse import quote

from memory_citadel.gate.shapes import is_iri
from memory_citadel.models import Memory, Status

CIT = "https://github.com/vineela34/memory-citadel/ns#"
MEM = "https://github.com/vineela34/memory-citadel/memory/"
PREFIXES: dict[str, str] = {
    "cit": CIT,
    "prov": "http://www.w3.org/ns/prov#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "ex": "https://example.org/",
}

_STATUS_TERM: dict[Status, str] = {
    Status.KEPT: "cit:Kept",
    Status.QUARANTINED: "cit:Quarantined",
    Status.ARCHIVED: "cit:Archived",
    Status.REJECTED: "cit:Rejected",
    Status.RELEASED: "cit:Released",
    Status.DISMISSED: "cit:Dismissed",
    Status.RETRACTED: "cit:Retracted",
}


def _iri(value: str) -> str:
    """Render a CURIE or IRI as a full Turtle IRI reference."""
    if value.startswith(("http://", "https://")):
        return f"<{quote(value, safe=':/#?&=%~.-_')}>"
    prefix, _, local = value.partition(":")
    base = PREFIXES.get(prefix)
    if base is not None:
        return f"<{base}{quote(local, safe='%~.-_/')}>"
    return f"<urn:x-citadel:{quote(prefix, safe='')}:{quote(local, safe='')}>"


def _literal(value: str, datatype: str = "xsd:string") -> str:
    escaped = (
        value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")
    )
    return f'"{escaped}"^^{datatype}'


def _agent(value: str) -> str:
    if is_iri(value):
        return _iri(value)
    return f"<urn:x-citadel:agent:{quote(value, safe='')}>"


def _memory_lines(memory: Memory) -> list[str]:
    claim, prov = memory.claim, memory.provenance
    obj = _iri(claim.object) if is_iri(claim.object) else _literal(claim.object)
    subject = _iri(claim.subject) if is_iri(claim.subject) else _literal(claim.subject)
    props = [
        f"a cit:{claim.kind.value}",
        f"cit:subject {subject}",
        f"cit:predicate {_iri(claim.predicate)}",
        f"cit:object {obj}",
        f"cit:status {_STATUS_TERM[memory.status]}",
        f"cit:sourceType cit:{prov.source_type.value}",
        f"cit:trustRank {_literal(str(memory.rank), 'xsd:integer')}",
        f"prov:wasAttributedTo {_agent(prov.attributed_to)}",
        f"cit:observedAt {_literal(prov.observed_at.isoformat(), 'xsd:dateTime')}",
        f"cit:validFrom {_literal(memory.valid_from.isoformat(), 'xsd:dateTime')}",
    ]
    if memory.valid_until is not None:
        props.append(f"cit:validUntil {_literal(memory.valid_until.isoformat(), 'xsd:dateTime')}")
    if memory.superseded_by is not None:
        props.append(f"cit:supersededBy <{MEM}{memory.superseded_by}>")
    props.extend(f"prov:wasDerivedFrom <{MEM}{source}>" for source in prov.derived_from)
    props.extend(f"cit:reason {_literal(code.value)}" for code in memory.reasons)
    body = " ;\n    ".join(props)
    return [f"<{MEM}{memory.id}>\n    {body} .", ""]


def to_turtle(memories: Iterable[Memory]) -> str:
    lines = [f"@prefix {p}: <{iri}> ." for p, iri in PREFIXES.items()]
    lines.append("")
    for memory in sorted(memories, key=lambda m: m.id):
        lines.extend(_memory_lines(memory))
    return "\n".join(lines)
