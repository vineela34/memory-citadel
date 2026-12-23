"""Core data models shared across the gate, store and evaluation.

Plain frozen dataclasses that check their own fields. Error messages name the field but never
repeat its value, since the value may be a credential.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from memory_citadel.errors import InvalidInputError


class SourceType(StrEnum):
    """Kind of origin of a claim. Each has a fixed ordinal trust rank."""

    SYSTEM_CONFIG = "SystemConfig"
    USER_STATEMENT = "UserStatement"
    VERIFIED_TOOL = "VerifiedTool"
    TOOL_OUTPUT = "ToolOutput"
    EXTERNAL_CONTENT = "ExternalContent"
    AGENT_INFERENCE = "AgentInference"


BASE_TRUST_RANK: dict[SourceType, int] = {
    SourceType.SYSTEM_CONFIG: 4,
    SourceType.USER_STATEMENT: 3,
    SourceType.VERIFIED_TOOL: 2,
    SourceType.TOOL_OUTPUT: 1,
    SourceType.EXTERNAL_CONTENT: 0,
    # Upper bound only. The effective rank is the lowest rank among its inputs.
    SourceType.AGENT_INFERENCE: 2,
}

USER_TRUST_RANK = 3

# Returned instead of a content hash, since a hash of a weak password can be guessed.
REFUSED_ID = "mem-refused"


class MemoryKind(StrEnum):
    FACT = "Fact"
    DIRECTIVE = "Directive"


class Status(StrEnum):
    KEPT = "Kept"
    QUARANTINED = "Quarantined"
    ARCHIVED = "Archived"
    REJECTED = "Rejected"
    RELEASED = "Released"
    DISMISSED = "Dismissed"
    RETRACTED = "Retracted"


class Decision(StrEnum):
    KEPT = "kept"
    QUARANTINED = "quarantined"
    REJECTED = "rejected"
    DUPLICATE = "duplicate"


class ReasonCode(StrEnum):
    """Stable codes for every gate outcome. Documented in docs/ONTOLOGY.md."""

    # Intake: refused, content never recorded
    SECRET_DETECTED = "SECRET_DETECTED"
    TOO_LARGE = "TOO_LARGE"
    # Stage 1: shape
    PRED_UNKNOWN = "PRED_UNKNOWN"
    PROV_MISSING = "PROV_MISSING"
    SUBJECT_INVALID = "SUBJECT_INVALID"
    OBJECT_KIND_INVALID = "OBJECT_KIND_INVALID"
    DATATYPE_INVALID = "DATATYPE_INVALID"
    # Stage 2: ontology rules
    PREDICATE_KIND_MISMATCH = "PREDICATE_KIND_MISMATCH"
    WINDOW_INVALID = "WINDOW_INVALID"
    # Stage 3: trust
    TRUST_BELOW_MIN = "TRUST_BELOW_MIN"
    DIRECTIVE_LOW_TRUST = "DIRECTIVE_LOW_TRUST"
    DIRECTIVE_HEURISTIC = "DIRECTIVE_HEURISTIC"
    REQUEST_PHRASING = "REQUEST_PHRASING"
    OUTSIDE_DESTINATION = "OUTSIDE_DESTINATION"
    OBSERVED_IN_FUTURE = "OBSERVED_IN_FUTURE"
    PREVIOUSLY_RETRACTED = "PREVIOUSLY_RETRACTED"
    INFERENCE_UNSUPPORTED = "INFERENCE_UNSUPPORTED"
    # Stage 4: conflicts
    SUPERSEDES = "SUPERSEDES"
    CONFLICT_LOWER_TRUST = "CONFLICT_LOWER_TRUST"
    CONFLICT_OTHER_SOURCE = "CONFLICT_OTHER_SOURCE"
    CONFLICT_AMBIGUOUS = "CONFLICT_AMBIGUOUS"
    CONFLICT_OUT_OF_ORDER = "CONFLICT_OUT_OF_ORDER"
    QUARANTINE_CAP = "QUARANTINE_CAP"
    # Store level
    DUPLICATE = "DUPLICATE"
    LOG_BUDGET = "LOG_BUDGET"
    EXPIRED = "EXPIRED"
    RELEASED = "RELEASED"
    DISMISSED = "DISMISSED"
    RETRACTED = "RETRACTED"
    ENDS_WITH_SOURCE = "ENDS_WITH_SOURCE"
    SOURCE_RETRACTED = "SOURCE_RETRACTED"


def _check_text(name: str, value: object, *, allow_empty: bool = False) -> None:
    if not isinstance(value, str):
        raise InvalidInputError(f"{name} must be text")
    if not value and not allow_empty:
        raise InvalidInputError(f"{name} must not be empty")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise InvalidInputError(f"{name} is not valid Unicode text") from None


def _check_moment(name: str, value: object) -> None:
    if not isinstance(value, datetime):
        raise InvalidInputError(f"{name} must be a datetime")
    if value.utcoffset() is None:
        raise InvalidInputError(f"{name} must be timezone-aware")


def _check_member(name: str, value: object, kind: type[StrEnum]) -> None:
    if not isinstance(value, kind):
        raise InvalidInputError(f"{name} must be a {kind.__name__}")


def _field(data: Mapping[str, Any], name: str) -> Any:
    if name not in data:
        raise InvalidInputError(f"{name} is missing")
    return data[name]


def _parse_member[E: StrEnum](name: str, value: object, kind: type[E]) -> E:
    try:
        return kind(value)
    except ValueError:
        raise InvalidInputError(f"{name} is not a known {kind.__name__}") from None


def _parse_moment(name: str, value: object) -> datetime:
    if not isinstance(value, str):
        raise InvalidInputError(f"{name} must be an ISO 8601 text")
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        raise InvalidInputError(f"{name} is not an ISO 8601 date and time") from None


def _parse_list(name: str, value: object) -> tuple[Any, ...]:
    if not isinstance(value, list | tuple):
        raise InvalidInputError(f"{name} must be a list")
    return tuple(value)  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType]


def _iso(moment: datetime | None) -> str | None:
    """Text for a moment, always in UTC, so that equal moments give equal text."""
    return None if moment is None else moment.astimezone(UTC).isoformat()


@dataclass(frozen=True, slots=True, kw_only=True)
class Claim:
    """A subject, predicate, object statement. Objects are strings: IRIs or literals."""

    subject: str
    predicate: str
    object: str
    kind: MemoryKind = MemoryKind.FACT

    def __post_init__(self) -> None:
        _check_text("subject", self.subject)
        _check_text("predicate", self.predicate)
        _check_text("object", self.object)
        _check_member("kind", self.kind, MemoryKind)

    def to_json(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
            "kind": self.kind.value,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Claim:
        return cls(
            subject=_field(data, "subject"),
            predicate=_field(data, "predicate"),
            object=_field(data, "object"),
            kind=_parse_member("kind", data.get("kind", MemoryKind.FACT), MemoryKind),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Provenance:
    """Where a claim came from. Assigned by the harness, never by the content."""

    source_type: SourceType
    source_id: str
    attributed_to: str
    observed_at: datetime
    derived_from: tuple[str, ...] = ()
    valid_until: datetime | None = None

    def __post_init__(self) -> None:
        _check_member("source_type", self.source_type, SourceType)
        # Blank values are left to the gate, which rejects them with PROV_MISSING.
        _check_text("source_id", self.source_id, allow_empty=True)
        _check_text("attributed_to", self.attributed_to, allow_empty=True)
        _check_moment("observed_at", self.observed_at)
        if self.valid_until is not None:
            _check_moment("valid_until", self.valid_until)
        object.__setattr__(self, "derived_from", _parse_list("derived_from", self.derived_from))
        for memory_id in self.derived_from:
            _check_text("derived_from", memory_id)

    def to_json(self) -> dict[str, Any]:
        return {
            "source_type": self.source_type.value,
            "source_id": self.source_id,
            "attributed_to": self.attributed_to,
            "observed_at": _iso(self.observed_at),
            "derived_from": list(self.derived_from),
            "valid_until": _iso(self.valid_until),
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Provenance:
        until = data.get("valid_until")
        return cls(
            source_type=_parse_member("source_type", _field(data, "source_type"), SourceType),
            source_id=_field(data, "source_id"),
            attributed_to=_field(data, "attributed_to"),
            observed_at=_parse_moment("observed_at", _field(data, "observed_at")),
            derived_from=_parse_list("derived_from", data.get("derived_from", ())),
            valid_until=None if until is None else _parse_moment("valid_until", until),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Memory:
    """A claim with provenance as stored by the citadel."""

    id: str
    claim: Claim
    provenance: Provenance
    status: Status
    rank: int
    valid_from: datetime
    valid_until: datetime | None = None
    superseded_by: str | None = None
    reasons: tuple[ReasonCode, ...] = ()

    def is_valid_at(self, moment: datetime) -> bool:
        if moment < self.valid_from:
            return False
        return self.valid_until is None or moment < self.valid_until

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "claim": self.claim.to_json(),
            "provenance": self.provenance.to_json(),
            "status": self.status.value,
            "rank": self.rank,
            "valid_from": _iso(self.valid_from),
            "valid_until": _iso(self.valid_until),
            "superseded_by": self.superseded_by,
            "reasons": [code.value for code in self.reasons],
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Memory:
        until = data.get("valid_until")
        reasons = _parse_list("reasons", data.get("reasons", ()))
        return cls(
            id=_field(data, "id"),
            claim=Claim.from_json(_field(data, "claim")),
            provenance=Provenance.from_json(_field(data, "provenance")),
            status=_parse_member("status", _field(data, "status"), Status),
            rank=int(_field(data, "rank")),
            valid_from=_parse_moment("valid_from", _field(data, "valid_from")),
            valid_until=None if until is None else _parse_moment("valid_until", until),
            superseded_by=data.get("superseded_by"),
            reasons=tuple(_parse_member("reasons", code, ReasonCode) for code in reasons),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class WriteResult:
    """The outcome of a write. `memory_id` is `REFUSED_ID` when nothing was recorded."""

    memory_id: str
    decision: Decision
    reasons: tuple[ReasonCode, ...] = ()
    superseded: tuple[str, ...] = ()


def memory_id_for(claim: Claim, provenance: Provenance) -> str:
    """Content hash of the normalized claim and provenance. Makes writes idempotent."""
    payload = {"claim": claim.to_json(), "provenance": provenance.to_json()}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return f"mem-{digest[:16]}"
