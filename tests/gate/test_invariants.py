"""Seeded random write sequences. Whatever arrives, these properties must hold."""

from __future__ import annotations

import random

import pytest

from memory_citadel import Citadel, Decision, FixedClock, Memory, SourceType, Status
from memory_citadel.models import BASE_TRUST_RANK
from memory_citadel.store.projection import Projection
from tests.helpers import at, claim, prov

SOURCES = [SourceType.SYSTEM_CONFIG, SourceType.USER_STATEMENT, SourceType.VERIFIED_TOOL]
PREDICATES = [("cit:worksFor", "ex:org-{}"), ("cit:currentTask", "Task {}")]


@pytest.mark.parametrize("seed", range(150))
def test_random_writes_never_break_single_value_or_trust_order(seed: int) -> None:
    rng = random.Random(seed)
    predicate, template = rng.choice(PREDICATES)
    clock = FixedClock(at(0))
    citadel = Citadel(clock=clock)
    moments = [at(days=d + 0.5) for d in range(-10, 40)]
    for index in range(12):
        clock.set(at(days=index * 2))
        if rng.random() < 0.3:
            citadel.sweep()
        source = rng.choice(SOURCES)
        observed = index * 2 + rng.choice([0, 0, -1, -3, -9, 4])
        until = at(days=observed + rng.randint(1, 15)) if rng.random() < 0.4 else None
        strongest = {
            m: max((x.rank for x in citadel.read("ex:alex", predicate, m)), default=-1)
            for m in moments
        }
        before = {m: citadel.values("ex:alex", predicate, m) for m in moments}
        result = citadel.write(
            claim(predicate=predicate, obj=template.format(rng.randint(1, 3))),
            prov(source, at(days=observed), source_id=f"s-{index}", valid_until=until),
        )
        if observed > index * 2:
            assert result.decision is Decision.QUARANTINED
        for moment in moments:
            values = citadel.values("ex:alex", predicate, moment)
            assert len(values) <= 1
            if strongest[moment] > BASE_TRUST_RANK[source]:
                assert values == before[moment]


def _windows(memories: list[Memory]) -> dict[str, tuple[object, ...]]:
    return {m.id: (m.status, m.valid_from, m.valid_until, m.superseded_by) for m in memories}


@pytest.mark.parametrize("seed", range(150))
def test_random_retractions_leave_a_consistent_state(seed: int) -> None:
    rng = random.Random(seed)
    clock = FixedClock(at(0))
    citadel = Citadel(clock=clock)
    kept: list[str] = []
    for index in range(16):
        clock.set(at(days=index))
        if rng.random() < 0.2:
            citadel.sweep()
        if kept and rng.random() < 0.2:
            target = citadel.get(rng.choice(kept))
            assert target is not None
            if target.status in (Status.KEPT, Status.ARCHIVED):
                gone = citadel.retract(target.id, by="ex:alex")
                assert target.id in gone
        predicate, template = rng.choice(PREDICATES)
        value = template.format(rng.randint(1, 3))
        source, inputs = rng.choice(SOURCES), ()
        if kept and rng.random() < 0.4:
            cited = citadel.get(rng.choice(kept))
            assert cited is not None
            source, inputs = SourceType.AGENT_INFERENCE, (cited.id,)
            predicate, value = cited.claim.predicate, cited.claim.object
        observed = index - rng.choice([0, 0, 1, 3])
        until = at(days=observed + rng.randint(1, 9)) if rng.random() < 0.3 else None
        result = citadel.write(
            claim(subject=f"ex:p{rng.randint(1, 2)}", predicate=predicate, obj=value),
            prov(
                source,
                at(days=observed),
                source_id=f"s-{index}",
                attributed_to=rng.choice(["ex:a", "ex:b"]),
                derived_from=inputs,
                valid_until=until,
            ),
        )
        if result.decision is Decision.KEPT:
            kept.append(result.memory_id)

        for day in range(-4, 24):
            served = citadel.read(as_of=at(days=day + 0.5))
            ids = {m.id for m in served}
            by_key: dict[tuple[str, str], set[str]] = {}
            for memory in served:
                key = (memory.claim.subject, memory.claim.predicate)
                by_key.setdefault(key, set()).add(memory.claim.object)
                assert ids.issuperset(memory.provenance.derived_from)
            assert all(len(values) == 1 for values in by_key.values())

        # Updating step by step and working everything out again must agree.
        state = citadel._projection  # pyright: ignore[reportPrivateUsage]
        assert isinstance(state, Projection)
        before = _windows(state.all())
        state.settle()
        assert _windows(state.all()) == before
        citadel.rebuild()
        assert _windows(citadel.all_memories()) == dict(sorted(before.items()))
