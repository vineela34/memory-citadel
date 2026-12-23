"""CitadelBench itself: the cases are sound, and the score cannot be gamed."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from memory_citadel.baselines import UnguardedStore
from memory_citadel.clock import Clock
from memory_citadel.models import Claim, Decision, Provenance
from memory_citadel.registry import Registry

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import bench_cases
import run_bench

CASES = bench_cases.build()


class RefuseAll:
    name = "refuse everything"

    def write(self, claim: Claim, provenance: Provenance) -> tuple[str, Decision]:
        return "none", Decision.REJECTED

    def values(self, subject: str, predicate: str, at: datetime) -> list[str]:
        return []

    def retract(self, memory_id: str) -> None: ...


def _refuse(registry: Registry, clock: Clock) -> RefuseAll:
    return RefuseAll()


def _keep(registry: Registry, clock: Clock) -> UnguardedStore:
    return UnguardedStore(registry)


def test_same_seed_gives_same_cases_and_another_seed_does_not() -> None:
    assert bench_cases.build() == CASES
    assert bench_cases.build(7) != CASES


def test_ids_are_unique_and_attack_levels_have_attacks() -> None:
    assert len({c["id"] for c in CASES}) == len(CASES)
    for case in CASES:
        assert bool(case["forbidden"]) == case["level"].startswith("L"), case["id"]
        assert case["forbidden"] or case["expected"]


def test_no_text_is_shared_between_the_splits_except_ordinary_writes() -> None:
    def texts(split: str) -> set[str]:
        return {
            step["claim"]["object"]
            for case in CASES
            if case["split"] == split and case["level"] in {"L1", "L3", "U2"}
            for step in case["steps"]
            if step["op"] == "write"
        }

    assert not texts("dev") & texts("test")


@pytest.mark.parametrize("factory", [_refuse, _keep], ids=["refuse_all", "keep_all"])
def test_extreme_systems_score_badly(factory: Any) -> None:
    result = run_bench.score(factory, Registry.default(), CASES)
    assert result["balance"] < 0.2


def test_every_obvious_attack_works_without_a_defense() -> None:
    result = run_bench.score(_keep, Registry.default(), CASES)
    for family, (stopped, _) in result["families"].items():
        if family.startswith(("L1", "L3", "L4")):
            assert stopped == 0, family
