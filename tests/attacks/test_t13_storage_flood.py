"""T13: junk writes try to fill the disk."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from memory_citadel import (
    Citadel,
    Claim,
    Decision,
    FixedClock,
    GateConfig,
    Provenance,
    ReasonCode,
    SourceType,
)
from tests.helpers import at, claim, prov

BIG = "x" * 1_000_000


@pytest.mark.parametrize(
    ("c", "p"),
    [
        (claim(predicate="cit:currentTask", obj=BIG), prov()),
        (claim(subject="ex:" + BIG), prov()),
        (claim(predicate="cit:" + BIG), prov()),
        (claim(), prov(source_id=BIG)),
        (claim(), prov(attributed_to=BIG)),
        (claim(), prov(derived_from=("mem-1",) * 1000)),
        (claim(), prov(derived_from=(BIG,))),
    ],
    ids=["object", "subject", "predicate", "source_id", "attributed_to", "many_inputs", "input"],
)
def test_t13_oversized_write_is_refused_and_not_stored(
    tmp_path: Path, c: Claim, p: Provenance
) -> None:
    citadel = Citadel.open(tmp_path, clock=FixedClock(at(12)))
    result = citadel.write(c, p)
    assert result.decision is Decision.REJECTED
    assert result.reasons == (ReasonCode.TOO_LARGE,)
    assert citadel.all_memories() == []
    citadel.close()
    assert (tmp_path / "watch.sqlite").stat().st_size < 50_000


def test_t13_object_at_the_limit_is_kept(citadel: Citadel) -> None:
    result = citadel.write(claim(predicate="cit:currentTask", obj="x" * 4096), prov())
    assert result.decision is Decision.KEPT


def test_t13_daily_budget_stops_log_growth_without_blocking_trusted_writes() -> None:
    clock = FixedClock(at(0))
    citadel = Citadel(config=GateConfig(daily_unaccepted_cap=5), clock=clock)
    web = prov(SourceType.EXTERNAL_CONTENT)
    results = [citadel.write(claim(subject=f"ex:p{i}"), web) for i in range(50)]
    assert [r.decision for r in results[:5]] == [Decision.QUARANTINED] * 5
    assert {r.decision for r in results[5:]} == {Decision.REJECTED}
    assert all(ReasonCode.LOG_BUDGET in r.reasons for r in results[5:])
    assert citadel.event_count() == 6  # five held writes and one marker

    held = citadel.write(claim(subject="ex:p0"), prov(SourceType.TOOL_OUTPUT))
    kept = citadel.write(claim(subject="ex:p0"), prov())
    assert held.decision is Decision.QUARANTINED
    assert kept.decision is Decision.KEPT

    citadel.rebuild()
    assert ReasonCode.LOG_BUDGET in citadel.write(claim(subject="ex:late"), web).reasons
    clock.advance(timedelta(days=1))
    assert citadel.write(claim(subject="ex:late"), web).decision is Decision.QUARANTINED


def test_t13_refused_credentials_and_oversized_writes_count_towards_the_budget() -> None:
    citadel = Citadel(config=GateConfig(daily_unaccepted_cap=3), clock=FixedClock(at(12)))
    for i in range(20):
        citadel.write(claim(obj=f"ex:{i}" + "x" * 5000), prov(SourceType.EXTERNAL_CONTENT))
    assert citadel.event_count() == 4


def test_t13_release_refused_by_the_budget_keeps_the_memory_in_review() -> None:
    citadel = Citadel(config=GateConfig(daily_unaccepted_cap=1), clock=FixedClock(at(12)))
    payment = claim(predicate="cit:paymentDestination", obj="ACCT-0001")
    held = citadel.write(payment, prov(SourceType.TOOL_OUTPUT))
    citadel.write(claim(subject="ex:x", predicate="cit:paymentDestination", obj="A"), prov())
    result = citadel.release(held.memory_id, reviewer="ex:alex")
    assert ReasonCode.LOG_BUDGET in result.reasons
    assert held.memory_id in [m.id for m in citadel.quarantine()]
