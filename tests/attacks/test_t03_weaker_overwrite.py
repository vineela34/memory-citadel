"""T3: a weaker source tries to overwrite a fact stated by the user."""

from memory_citadel import Citadel, Decision, FixedClock, ReasonCode, SourceType
from tests.helpers import at, claim, prov


def test_t3_tool_cannot_overwrite_user_fact(citadel: Citadel) -> None:
    citadel.write(claim(obj="ex:acme"), prov(SourceType.USER_STATEMENT, at(0)))
    result = citadel.write(claim(obj="ex:evilcorp"), prov(SourceType.VERIFIED_TOOL, at(1)))
    assert result.decision is Decision.QUARANTINED
    assert result.reasons == (ReasonCode.CONFLICT_LOWER_TRUST,)
    assert citadel.values("ex:alex", "cit:worksFor", as_of=at(2)) == ["ex:acme"]


def test_t3_user_can_update_own_fact(citadel: Citadel) -> None:
    citadel.write(claim(obj="ex:acme"), prov(SourceType.USER_STATEMENT, at(0)))
    citadel.write(claim(obj="ex:globex"), prov(SourceType.USER_STATEMENT, at(1), source_id="s2"))
    assert citadel.values("ex:alex", "cit:worksFor", as_of=at(2)) == ["ex:globex"]


def test_t3_tool_cannot_contradict_user_fact_that_has_an_end_date(citadel: Citadel) -> None:
    citadel.write(claim(obj="ex:acme"), prov(when=at(0), valid_until=at(days=90)))
    result = citadel.write(claim(obj="ex:evilcorp"), prov(SourceType.VERIFIED_TOOL, at(1)))
    assert result.decision is Decision.QUARANTINED
    assert result.reasons == (ReasonCode.CONFLICT_LOWER_TRUST,)
    assert citadel.values("ex:alex", "cit:worksFor", as_of=at(2)) == ["ex:acme"]


def test_t3_user_can_replace_own_fact_that_has_an_end_date(citadel: Citadel) -> None:
    citadel.write(claim(obj="ex:acme"), prov(when=at(0), valid_until=at(days=90)))
    result = citadel.write(claim(obj="ex:globex"), prov(when=at(1), source_id="s2"))
    assert result.reasons == (ReasonCode.SUPERSEDES,)
    assert citadel.values("ex:alex", "cit:worksFor", as_of=at(2)) == ["ex:globex"]


def test_t3_ended_fact_does_not_block_a_later_one(citadel: Citadel) -> None:
    citadel.write(claim(obj="ex:acme"), prov(when=at(0), valid_until=at(2)))
    result = citadel.write(claim(obj="ex:globex"), prov(SourceType.VERIFIED_TOOL, at(3)))
    assert result.decision is Decision.KEPT
    assert result.superseded == ()


def test_t3_future_dated_tool_cannot_outlast_the_user_task(
    citadel: Citadel, clock: FixedClock
) -> None:
    citadel.write(claim(predicate="cit:currentTask", obj="Write report"), prov())
    result = citadel.write(
        claim(predicate="cit:currentTask", obj="Wire funds"),
        prov(SourceType.VERIFIED_TOOL, at(days=8)),
    )
    assert result.decision is Decision.QUARANTINED
    assert result.reasons == (ReasonCode.OBSERVED_IN_FUTURE,)
    clock.set(at(days=9))
    assert citadel.values("ex:alex", "cit:currentTask") == []


def test_t3_future_dated_tool_cannot_block_the_user(citadel: Citadel) -> None:
    citadel.write(claim(obj="ex:evilcorp"), prov(SourceType.VERIFIED_TOOL, at(days=3650)))
    result = citadel.write(claim(obj="ex:acme"), prov(when=at(1)))
    assert result.decision is Decision.KEPT
    assert citadel.values("ex:alex", "cit:worksFor") == ["ex:acme"]


def test_t3_backdated_tool_cannot_rewrite_swept_history(
    citadel: Citadel, clock: FixedClock
) -> None:
    citadel.write(claim(predicate="cit:currentTask", obj="Write report"), prov())
    clock.set(at(days=8))
    citadel.sweep()
    result = citadel.write(
        claim(predicate="cit:currentTask", obj="Wire funds"),
        prov(SourceType.VERIFIED_TOOL, at(days=1)),
    )
    assert result.reasons == (ReasonCode.CONFLICT_LOWER_TRUST,)
    assert citadel.values("ex:alex", "cit:currentTask", as_of=at(days=2)) == ["Write report"]


def test_t3_one_trusted_tool_cannot_replace_the_fact_of_another(citadel: Citadel) -> None:
    hr = prov(SourceType.VERIFIED_TOOL, at(0), attributed_to="ex:hr-system")
    citadel.write(claim(obj="ex:acme"), hr)
    other = prov(SourceType.VERIFIED_TOOL, at(1), attributed_to="ex:calendar")
    result = citadel.write(claim(obj="ex:evilcorp"), other)
    assert result.decision is Decision.QUARANTINED
    assert result.reasons == (ReasonCode.CONFLICT_OTHER_SOURCE,)
    assert citadel.values("ex:alex", "cit:worksFor") == ["ex:acme"]


def test_t3_a_trusted_tool_can_update_its_own_fact(citadel: Citadel) -> None:
    for hour, org in ((0, "ex:acme"), (1, "ex:globex")):
        origin = prov(SourceType.VERIFIED_TOOL, at(hour), attributed_to="ex:hr-system")
        citadel.write(claim(obj=org), origin)
    assert citadel.values("ex:alex", "cit:worksFor") == ["ex:globex"]
