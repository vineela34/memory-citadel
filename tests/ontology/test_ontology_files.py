"""The Turtle files parse and stay in sync with the predicate registry."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from memory_citadel.registry import Registry

ROOT = Path(__file__).resolve().parents[2]
TTL_FILES = [
    ROOT / "ontology" / "citadel.ttl",
    ROOT / "ontology" / "predicates.ttl",
    ROOT / "shapes" / "core.ttl",
]


def _load_generator():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(
        "gen_ontology", ROOT / "scripts" / "gen_ontology.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["gen_ontology"] = module
    spec.loader.exec_module(module)
    return module


def test_predicates_ttl_is_up_to_date() -> None:
    generator = _load_generator()
    expected: str = generator.render(Registry.default())
    actual = (ROOT / "ontology" / "predicates.ttl").read_text(encoding="utf-8")
    assert actual == expected, "run: uv run python scripts/gen_ontology.py"


@pytest.mark.parametrize("path", TTL_FILES, ids=lambda p: p.name)
def test_turtle_file_parses(path: Path) -> None:
    rdflib = pytest.importorskip("rdflib")
    graph = rdflib.Graph()
    graph.parse(path, format="turtle")
    assert len(graph) > 0


def test_every_registry_predicate_is_declared_in_turtle() -> None:
    rdflib = pytest.importorskip("rdflib")
    graph = rdflib.Graph()
    graph.parse(ROOT / "ontology" / "predicates.ttl", format="turtle")
    cit = rdflib.Namespace("https://github.com/vineela34/memory-citadel/ns#")
    declared = {str(s) for s in graph.subjects(rdflib.RDF.type, cit.Predicate)}
    for policy in Registry.default():
        local = policy.name.removeprefix("cit:")
        assert str(cit[local]) in declared
