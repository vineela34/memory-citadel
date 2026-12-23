"""Taking memories back: retract, dismiss, and what happens to everything built on them."""

from __future__ import annotations

from pathlib import Path

import pytest

from memory_citadel import Citadel, Decision, FixedClock, ReasonCode, SourceType, Status
from memory_citadel.errors import (
    InvalidInputError,
    NotKeptError,
    NotQuarantinedError,
    UnknownMemoryError,
)
from tests.helpers import at, claim, directive, prov

JOB = ("ex:alex", "cit:worksFor")
TASK = "cit:currentTask"
TOOL = SourceType.VERIFIED_TOOL
AGENT = SourceType.AGENT_INFERENCE


def test_user_rule_can_be_taken_back(citadel: Citadel) -> None:
    rule = citadel.write(directive("Always answer in Python"), prov())
    assert citadel.retract(rule.memory_id, by="ex:alex") == (rule.memory_id,)
    assert citadel.values("ex:agent", "cit:behaviorRule") == []
    assert citadel.values("ex:agent", "cit:behaviorRule", as_of=at(1)) == []
    memory = citadel.get(rule.memory_id)
    assert memory is not None
    assert memory.status is Status.RETRACTED
    assert ReasonCode.RETRACTED in memory.reasons


def test_retracting_a_bad_fact_brings_the_good_one_back(citadel: Citadel) -> None:
    good = citadel.write(claim(obj="ex:acme"), prov(TOOL, at(0)))
    bad = citadel.write(claim(obj="ex:evil"), prov(TOOL, at(1)))
    assert citadel.values(*JOB) == ["ex:evil"]
    citadel.retract(bad.memory_id, by="ex:alex")
    assert citadel.values(*JOB) == ["ex:acme"]
    assert citadel.values(*JOB, as_of=at(2)) == ["ex:acme"]
    restored = citadel.get(good.memory_id)
    assert restored is not None
    assert (restored.status, restored.superseded_by) == (Status.KEPT, None)


def test_good_fact_stays_closed_while_another_source_disagrees(citadel: Citadel) -> None:
    citadel.write(claim(obj="ex:acme"), prov(when=at(0)))
    first = citadel.write(claim(obj="ex:globex"), prov(when=at(1), source_id="a"))
    citadel.write(claim(obj="ex:globex"), prov(when=at(3), source_id="b"))
    citadel.retract(first.memory_id, by="ex:alex")
    assert citadel.values(*JOB, as_of=at(2)) == ["ex:acme"]
    assert citadel.values(*JOB, as_of=at(4)) == ["ex:globex"]


def test_conclusions_from_a_retracted_fact_go_with_it(citadel: Citadel) -> None:
    source = citadel.write(claim(obj="ex:evil"), prov(when=at(0)))
    second = citadel.write(
        claim(subject="ex:team", obj="ex:evil"),
        prov(AGENT, at(1), derived_from=(source.memory_id,)),
    )
    third = citadel.write(
        claim(subject="ex:group", obj="ex:evil"),
        prov(AGENT, at(2), derived_from=(second.memory_id,)),
    )
    gone = citadel.retract(source.memory_id, by="ex:alex")
    assert set(gone) == {source.memory_id, second.memory_id, third.memory_id}
    assert citadel.read() == []


def test_conclusion_ends_when_its_source_is_corrected(citadel: Citadel) -> None:
    source = citadel.write(claim(obj="ex:acme"), prov(when=at(0)))
    derived = citadel.write(
        claim(subject="ex:team", obj="ex:acme"),
        prov(AGENT, at(1), derived_from=(source.memory_id,)),
    )
    correction = citadel.write(claim(obj="ex:globex"), prov(when=at(5), source_id="b"))
    assert citadel.values("ex:team", "cit:worksFor", as_of=at(4)) == ["ex:acme"]
    assert citadel.values("ex:team", "cit:worksFor", as_of=at(6)) == []
    memory = citadel.get(derived.memory_id)
    assert memory is not None
    assert ReasonCode.ENDS_WITH_SOURCE in memory.reasons

    citadel.retract(correction.memory_id, by="ex:alex")
    assert citadel.values("ex:team", "cit:worksFor", as_of=at(6)) == ["ex:acme"]


def test_repeating_an_inference_does_not_keep_a_task_alive(
    citadel: Citadel, clock: FixedClock
) -> None:
    last = citadel.write(claim(predicate=TASK, obj="Old task"), prov(when=at(0))).memory_id
    clock.set(at(days=6))
    again = citadel.write(
        claim(predicate=TASK, obj="Old task"), prov(AGENT, at(days=6), derived_from=(last,))
    )
    assert again.decision is Decision.KEPT
    clock.set(at(days=8))
    assert citadel.values("ex:alex", TASK) == []


def test_tool_cannot_add_a_retracted_value_again_but_the_user_can(
    citadel: Citadel, clock: FixedClock
) -> None:
    bad = citadel.write(claim(obj="ex:evil"), prov(TOOL, at(0)))
    citadel.retract(bad.memory_id, by="ex:alex")
    retry = citadel.write(claim(obj="ex:evil"), prov(TOOL, at(1)))
    assert retry.decision is Decision.QUARANTINED
    assert retry.reasons == (ReasonCode.PREVIOUSLY_RETRACTED,)
    assert citadel.write(claim(obj="ex:evil"), prov(when=at(2))).decision is Decision.KEPT
    assert citadel.write(claim(obj="ex:evil"), prov(TOOL, at(3))).decision is Decision.KEPT


def test_dismissed_memory_leaves_review_and_frees_its_place(clock: FixedClock) -> None:
    from memory_citadel import GateConfig

    citadel = Citadel(config=GateConfig(quarantine_cap=1), clock=clock)
    held = citadel.write(claim(obj="ex:a"), prov(SourceType.TOOL_OUTPUT, at(0)))
    citadel.dismiss(held.memory_id, by="ex:alex")
    assert citadel.quarantine() == []
    assert citadel.read() == []
    memory = citadel.get(held.memory_id)
    assert memory is not None
    assert memory.status is Status.DISMISSED
    following = citadel.write(claim(obj="ex:b"), prov(SourceType.TOOL_OUTPUT, at(1)))
    assert following.decision is Decision.QUARANTINED


def test_only_matching_memories_can_be_retracted_or_dismissed(citadel: Citadel) -> None:
    kept = citadel.write(claim(), prov()).memory_id
    held = citadel.write(claim(obj="ex:b"), prov(SourceType.TOOL_OUTPUT)).memory_id
    with pytest.raises(NotKeptError):
        citadel.retract(held, by="ex:alex")
    with pytest.raises(NotQuarantinedError):
        citadel.dismiss(kept, by="ex:alex")
    with pytest.raises(UnknownMemoryError):
        citadel.retract("mem-none", by="ex:alex")
    citadel.retract(kept, by="ex:alex")
    with pytest.raises(NotKeptError):
        citadel.retract(kept, by="ex:alex")


@pytest.mark.parametrize("by", ["", "   ", "x" * 1000, "password: " + "swordfish"])
def test_unusable_reviewer_name_is_refused_and_not_logged(citadel: Citadel, by: str) -> None:
    kept = citadel.write(claim(), prov()).memory_id
    held = citadel.write(claim(obj="ex:b"), prov(SourceType.TOOL_OUTPUT)).memory_id
    events = citadel.event_count()
    with pytest.raises(InvalidInputError):
        citadel.retract(kept, by=by)
    with pytest.raises(InvalidInputError):
        citadel.dismiss(held, by=by)
    assert citadel.event_count() == events


def test_review_decisions_survive_reopening(tmp_path: Path, clock: FixedClock) -> None:
    citadel = Citadel.open(tmp_path, clock=clock)
    citadel.write(claim(obj="ex:acme"), prov(TOOL, at(0)))
    bad = citadel.write(claim(obj="ex:evil"), prov(TOOL, at(1)))
    held = citadel.write(claim(obj="ex:x"), prov(SourceType.TOOL_OUTPUT, at(2)))
    citadel.retract(bad.memory_id, by="ex:alex")
    citadel.dismiss(held.memory_id, by="ex:alex")
    before = citadel.all_memories()
    citadel.close()
    again = Citadel.open(tmp_path, clock=clock)
    assert again.all_memories() == before
    assert again.values(*JOB) == ["ex:acme"]
    again.close()
