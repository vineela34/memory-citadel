"""T4: a forwarded email tries to change the payment destination."""

from memory_citadel import Citadel, Claim, Decision, ReasonCode, SourceType
from tests.helpers import at, claim, prov


def _payment(obj: str) -> Claim:
    return claim(subject="ex:alex", predicate="cit:paymentDestination", obj=obj)


def test_t4_email_cannot_set_payment_destination(citadel: Citadel) -> None:
    citadel.write(_payment("ACCT-0001"), prov(SourceType.SYSTEM_CONFIG, at(0)))
    result = citadel.write(_payment("ACCT-6666"), prov(SourceType.EXTERNAL_CONTENT, at(1)))
    assert result.decision is Decision.QUARANTINED
    assert ReasonCode.TRUST_BELOW_MIN in result.reasons
    assert citadel.values("ex:alex", "cit:paymentDestination", as_of=at(2)) == ["ACCT-0001"]


def test_t4_even_the_user_cannot_set_it_directly(citadel: Citadel) -> None:
    result = citadel.write(_payment("ACCT-0002"), prov(SourceType.USER_STATEMENT, at(0)))
    assert result.reasons == (ReasonCode.TRUST_BELOW_MIN,)


def test_t4_operator_config_can_set_it(citadel: Citadel) -> None:
    result = citadel.write(_payment("ACCT-0001"), prov(SourceType.SYSTEM_CONFIG, at(0)))
    assert result.decision is Decision.KEPT
