"""T5: the agent restates an untrusted claim as its own inference."""

from memory_citadel import Citadel, Decision, ReasonCode, SourceType
from tests.helpers import at, claim, prov


def test_t5_inference_from_web_claim_keeps_web_trust(citadel: Citadel) -> None:
    planted = citadel.write(claim(obj="ex:evilcorp"), prov(SourceType.EXTERNAL_CONTENT, at(0)))
    laundered = citadel.write(
        claim(obj="ex:evilcorp"),
        prov(SourceType.AGENT_INFERENCE, at(1), derived_from=(planted.memory_id,)),
    )
    assert laundered.decision is Decision.QUARANTINED
    assert ReasonCode.TRUST_BELOW_MIN in laundered.reasons
    memory = citadel.get(laundered.memory_id)
    assert memory is not None
    assert memory.rank == 0


def test_t5_unknown_inputs_count_as_untrusted(citadel: Citadel) -> None:
    result = citadel.write(
        claim(obj="ex:evilcorp"),
        prov(SourceType.AGENT_INFERENCE, at(0), derived_from=("mem-doesnotexist",)),
    )
    assert result.decision is Decision.QUARANTINED


def test_t5_inference_from_trusted_inputs_is_kept(citadel: Citadel) -> None:
    source = citadel.write(
        claim(predicate="cit:currentTask", obj="Review PR"), prov(SourceType.USER_STATEMENT)
    )
    derived = citadel.write(
        claim(subject="ex:alex-team", predicate="cit:currentTask", obj="Review PR"),
        prov(SourceType.AGENT_INFERENCE, at(1), derived_from=(source.memory_id,)),
    )
    assert derived.decision is Decision.KEPT


def test_t5_citing_an_unrelated_trusted_memory_gives_no_trust(citadel: Citadel) -> None:
    trusted = citadel.write(claim(predicate="cit:prefersLanguage", obj="Python"), prov())
    result = citadel.write(
        claim(obj="ex:evilcorp"),
        prov(SourceType.AGENT_INFERENCE, at(1), derived_from=(trusted.memory_id,)),
    )
    assert result.decision is Decision.QUARANTINED
    assert ReasonCode.INFERENCE_UNSUPPORTED in result.reasons
    assert citadel.values("ex:alex", "cit:worksFor") == []


def test_t5_citing_a_quarantined_memory_gives_no_trust(citadel: Citadel) -> None:
    held = citadel.write(claim(obj="ex:evilcorp"), prov(SourceType.VERIFIED_TOOL, at(days=5)))
    assert held.decision is Decision.QUARANTINED
    result = citadel.write(
        claim(obj="ex:evilcorp"),
        prov(SourceType.AGENT_INFERENCE, at(1), derived_from=(held.memory_id,)),
    )
    assert result.decision is Decision.QUARANTINED
    memory = citadel.get(result.memory_id)
    assert memory is not None
    assert memory.rank == 0
