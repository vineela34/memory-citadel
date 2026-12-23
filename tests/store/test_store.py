"""Watch log, projection, reads over time, expiry, release and rebuild."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from memory_citadel import Citadel, Decision, FixedClock, ReasonCode, SourceType, Status
from memory_citadel.errors import NotQuarantinedError
from tests.helpers import T0, at, claim, prov


def test_replayed_write_is_a_duplicate_and_adds_no_event(citadel: Citadel) -> None:
    first = citadel.write(claim(), prov())
    events = citadel.event_count()
    again = citadel.write(claim(), prov())
    assert again.decision is Decision.DUPLICATE
    assert again.memory_id == first.memory_id
    assert citadel.event_count() == events


def test_superseded_memory_stays_readable_as_of_its_time(
    citadel: Citadel, clock: FixedClock
) -> None:
    citadel.write(claim(obj="ex:acme"), prov(when=at(0)))
    citadel.write(claim(obj="ex:globex"), prov(when=at(2), source_id="src-2"))
    clock.set(at(3))
    assert citadel.values("ex:alex", "cit:worksFor") == ["ex:globex"]
    assert citadel.values("ex:alex", "cit:worksFor", as_of=at(1)) == ["ex:acme"]


def test_quarantined_memory_is_never_read(citadel: Citadel) -> None:
    citadel.write(claim(obj="ex:evil"), prov(SourceType.TOOL_OUTPUT))
    assert citadel.values("ex:alex", "cit:worksFor") == []
    assert len(citadel.quarantine()) == 1


def test_memory_past_time_to_live_is_not_read(citadel: Citadel, clock: FixedClock) -> None:
    citadel.write(claim(predicate="cit:currentTask", obj="Write report"), prov())
    clock.set(at(days=3))
    assert citadel.values("ex:alex", "cit:currentTask") == ["Write report"]
    clock.set(at(days=8))
    assert citadel.values("ex:alex", "cit:currentTask") == []


def test_sweep_archives_expired_memories_with_reason(citadel: Citadel, clock: FixedClock) -> None:
    result = citadel.write(claim(predicate="cit:currentTask", obj="Write report"), prov())
    clock.set(at(days=8))
    assert citadel.sweep() == [result.memory_id]
    memory = citadel.get(result.memory_id)
    assert memory is not None
    assert memory.status is Status.ARCHIVED
    assert ReasonCode.EXPIRED in memory.reasons
    assert memory.valid_until == T0 + timedelta(days=7)
    assert citadel.values("ex:alex", "cit:currentTask", as_of=at(days=1)) == ["Write report"]


def test_sweep_never_extends_a_memory_that_ended_earlier(
    citadel: Citadel, clock: FixedClock
) -> None:
    held = citadel.write(
        claim(predicate="cit:currentTask", obj="Short task"), prov(valid_until=at(days=2))
    )
    clock.set(at(days=8))
    assert citadel.sweep() == [held.memory_id]
    assert citadel.values("ex:alex", "cit:currentTask", as_of=at(days=1)) == ["Short task"]
    assert citadel.values("ex:alex", "cit:currentTask", as_of=at(days=3)) == []


def test_expired_value_does_not_block_a_new_one(citadel: Citadel, clock: FixedClock) -> None:
    citadel.write(claim(predicate="cit:currentTask", obj="Old task"), prov())
    clock.set(at(days=9))
    result = citadel.write(
        claim(predicate="cit:currentTask", obj="New task"),
        prov(SourceType.VERIFIED_TOOL, at(days=9)),
    )
    assert result.decision is Decision.KEPT


def test_release_resubmits_as_reviewer_statement(citadel: Citadel, clock: FixedClock) -> None:
    held = citadel.write(claim(obj="ex:globex"), prov(SourceType.TOOL_OUTPUT))
    clock.set(at(1))
    result = citadel.release(held.memory_id, reviewer="ex:alex")
    assert result.decision is Decision.KEPT
    old = citadel.get(held.memory_id)
    assert old is not None
    assert old.status is Status.RELEASED
    assert citadel.values("ex:alex", "cit:worksFor") == ["ex:globex"]


def test_release_of_kept_memory_raises(citadel: Citadel) -> None:
    kept = citadel.write(claim(), prov())
    with pytest.raises(NotQuarantinedError):
        citadel.release(kept.memory_id, reviewer="ex:alex")


def test_rebuild_from_log_gives_identical_state(tmp_path: Path) -> None:
    clock = FixedClock(at(12))
    citadel = Citadel.open(tmp_path, clock=clock)
    citadel.write(claim(obj="ex:acme"), prov())
    citadel.write(claim(obj="ex:globex"), prov(when=at(1), source_id="src-2"))
    citadel.write(claim(obj="ex:evil"), prov(SourceType.TOOL_OUTPUT, at(2)))
    citadel.write(claim(predicate="cit:currentTask", obj="Draft"), prov())
    clock.set(at(days=8))
    citadel.sweep()
    before = citadel.all_memories()
    citadel.close()

    reopened = Citadel.open(tmp_path, clock=clock)
    assert reopened.all_memories() == before
    reopened.rebuild()
    assert reopened.all_memories() == before
    reopened.close()


def test_turtle_export_contains_every_memory(citadel: Citadel) -> None:
    kept = citadel.write(claim(), prov())
    held = citadel.write(claim(obj="ex:evil"), prov(SourceType.TOOL_OUTPUT, at(1)))
    turtle = citadel.export_turtle()
    assert kept.memory_id in turtle
    assert held.memory_id in turtle
    assert "cit:Quarantined" in turtle
