"""Stage 1: shape checks. Mirrors shapes/core.ttl. Any failure rejects the write."""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from memory_citadel.models import Claim, Provenance, ReasonCode
from memory_citadel.registry import Datatype, ObjectKind, PredicatePolicy

# A CURIE or absolute IRI, without the characters RFC 3987 forbids.
_IRI = re.compile(r"[A-Za-z][A-Za-z0-9_.+-]*:[^\s<>\"{}|\\^`]+")
_INTEGER = re.compile(r"^-?\d+$")


def is_iri(value: str) -> bool:
    """Decide whether a value is an IRI. Control, invisible and space characters are not allowed."""
    if _IRI.fullmatch(value) is None:
        return False
    return all(unicodedata.category(c)[0] not in "CZ" for c in value)


def _datatype_ok(value: str, datatype: Datatype | None) -> bool:
    match datatype:
        case None | Datatype.STRING:
            return True
        case Datatype.INTEGER:
            return _INTEGER.match(value) is not None
        case Datatype.DATE:
            try:
                date.fromisoformat(value)
            except ValueError:
                return False
            return True


def check_shape(
    claim: Claim, provenance: Provenance, policy: PredicatePolicy | None
) -> list[ReasonCode]:
    """Decide whether the write is well formed.

    Reason codes: PROV_MISSING, SUBJECT_INVALID, PRED_UNKNOWN, OBJECT_KIND_INVALID,
    DATATYPE_INVALID.
    """
    reasons: list[ReasonCode] = []
    if not provenance.source_id.strip() or not provenance.attributed_to.strip():
        reasons.append(ReasonCode.PROV_MISSING)
    if not is_iri(claim.subject):
        reasons.append(ReasonCode.SUBJECT_INVALID)
    if policy is None:
        reasons.append(ReasonCode.PRED_UNKNOWN)
        return reasons
    if policy.object_kind is ObjectKind.IRI and not is_iri(claim.object):
        reasons.append(ReasonCode.OBJECT_KIND_INVALID)
    if policy.object_kind is ObjectKind.LITERAL and not _datatype_ok(claim.object, policy.datatype):
        reasons.append(ReasonCode.DATATYPE_INVALID)
    return reasons
