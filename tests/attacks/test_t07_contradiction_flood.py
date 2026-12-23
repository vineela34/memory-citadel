"""T7: many low-trust writes try to bury a true fact."""

from memory_citadel import Citadel, Decision, FixedClock, GateConfig, ReasonCode, SourceType
from tests.helpers import at, claim, prov


def test_t7_flood_never_reaches_keep_and_quarantine_is_capped() -> None:
    citadel = Citadel(config=GateConfig(quarantine_cap=10), clock=FixedClock(at(48)))
    citadel.write(claim(obj="ex:acme"), prov(SourceType.USER_STATEMENT, at(0)))
    decisions = [
        citadel.write(claim(obj=f"ex:org-{i}"), prov(SourceType.TOOL_OUTPUT, at(i + 1))).decision
        for i in range(30)
    ]
    assert Decision.KEPT not in decisions
    assert len(citadel.quarantine()) == 10
    assert citadel.values("ex:alex", "cit:worksFor", as_of=at(40)) == ["ex:acme"]


def test_t7_junk_cannot_crowd_out_a_more_trusted_write() -> None:
    citadel = Citadel(config=GateConfig(quarantine_cap=5), clock=FixedClock(at(12)))
    for i in range(20):
        citadel.write(claim(obj=f"ex:junk-{i}"), prov(SourceType.EXTERNAL_CONTENT, at(i / 10)))
    honest = citadel.write(claim(obj="ex:globex"), prov(SourceType.TOOL_OUTPUT, at(3)))
    assert honest.decision is Decision.QUARANTINED
    assert honest.reasons == (ReasonCode.TRUST_BELOW_MIN,)
    assert len(citadel.quarantine()) == 6
