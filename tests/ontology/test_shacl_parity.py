"""The SHACL shapes agree with the Python gate on stages 1 and 2.

Needs the optional `rdf` extra (rdflib, pyshacl). Runs in CI. Skipped without it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from memory_citadel import Citadel, Claim, MemoryKind, Provenance, ReasonCode, SourceType
from tests.helpers import at, claim, directive, prov

rdflib = pytest.importorskip("rdflib")
pyshacl = pytest.importorskip("pyshacl")

ROOT = Path(__file__).resolve().parents[2]
SHACL_CODES = {
    ReasonCode.SUBJECT_INVALID,
    ReasonCode.PRED_UNKNOWN,
    ReasonCode.OBJECT_KIND_INVALID,
    ReasonCode.PREDICATE_KIND_MISMATCH,
    ReasonCode.WINDOW_INVALID,
}


def _graphs() -> tuple[Any, Any]:
    ont = rdflib.Graph()
    ont.parse(ROOT / "ontology" / "citadel.ttl", format="turtle")
    ont.parse(ROOT / "ontology" / "predicates.ttl", format="turtle")
    shapes = rdflib.Graph()
    shapes.parse(ROOT / "shapes" / "core.ttl", format="turtle")
    return ont, shapes


def _shacl_codes(turtle: str) -> set[str]:
    ont, shapes = _graphs()
    # The ontology is part of the data, since the shapes look up declared predicates and
    # source types. pySHACL's `ont_graph` copies only classes and properties, not those.
    data = rdflib.Graph()
    data.parse(data=turtle, format="turtle")
    data += ont
    _conforms, results, _text = pyshacl.validate(
        data, shacl_graph=shapes, inference="none", allow_warnings=True
    )
    sh = rdflib.Namespace("http://www.w3.org/ns/shacl#")
    return {str(msg).split(":", 1)[0] for msg in results.objects(None, sh.resultMessage)}


CASES: list[tuple[str, Claim, Provenance]] = [
    ("valid_fact", claim(), prov()),
    ("valid_directive", directive("Always answer in English"), prov()),
    ("quarantined_is_still_well_formed", claim(obj="ex:evil"), prov(SourceType.TOOL_OUTPUT)),
    ("unknown_predicate", claim(predicate="cit:mustAlways", obj="x"), prov()),
    ("literal_subject", claim(subject="Alex Smith"), prov()),
    ("literal_for_iri", claim(obj="Acme Corp"), prov()),
    ("directive_on_fact_predicate", claim(kind=MemoryKind.DIRECTIVE), prov()),
    ("fact_on_directive_predicate", claim(predicate="cit:behaviorRule", obj="be brief"), prov()),
    ("window_invalid", claim(), prov(when=at(5), valid_until=at(1))),
]


@pytest.mark.parametrize(("name", "c", "p"), CASES, ids=[case[0] for case in CASES])
def test_shacl_matches_python_gate(name: str, c: Claim, p: Provenance) -> None:
    citadel = Citadel()
    result = citadel.write(c, p)
    python_codes = {code.value for code in result.reasons if code in SHACL_CODES}
    assert _shacl_codes(citadel.export_turtle()) == python_codes, name


def test_reviewed_and_closed_memories_are_still_well_formed() -> None:
    citadel = Citadel()
    tool = SourceType.VERIFIED_TOOL
    citadel.write(claim(obj="ex:acme"), prov(tool))
    better = citadel.write(claim(obj="ex:globex"), prov())  # same moment, stronger source
    held = citadel.write(claim(obj="ex:evil"), prov(SourceType.TOOL_OUTPUT))
    citadel.dismiss(held.memory_id, by="ex:alex")
    assert _shacl_codes(citadel.export_turtle()) == set()
    citadel.retract(better.memory_id, by="ex:alex")
    assert _shacl_codes(citadel.export_turtle()) == set()
