"""The data models check their own input, using the standard library only."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from memory_citadel import Claim, Provenance, SourceType
from memory_citadel.errors import InvalidInputError, RegistryError
from memory_citadel.models import Memory, memory_id_for
from memory_citadel.registry import Registry
from tests.helpers import T0, claim, prov

FACT: dict[str, Any] = {"subject": "ex:a", "predicate": "cit:p", "object": "ex:b", "kind": "Fact"}
ORIGIN: dict[str, Any] = {
    "source_type": "UserStatement",
    "source_id": "s",
    "attributed_to": "ex:a",
    "observed_at": "2026-12-18T10:00:00+00:00",
}


@pytest.mark.parametrize(
    "change",
    [
        {"subject": ""},
        {"object": 5},
        {"object": None},
        {"object": ["ex:b"]},
        {"object": "\ud800"},
        {"kind": "Rumor"},
    ],
)
def test_invalid_claim_is_refused(change: dict[str, Any]) -> None:
    with pytest.raises(InvalidInputError):
        Claim.from_json(FACT | change)


@pytest.mark.parametrize(
    "change",
    [
        {"source_type": "Boss"},
        {"source_id": 7},
        {"observed_at": "yesterday"},
        {"observed_at": "2026-12-18T10:00:00"},
        {"observed_at": None},
        {"valid_until": "2026-12-18T10:00:00"},
        {"derived_from": "mem-1"},
        {"derived_from": [1]},
    ],
)
def test_invalid_provenance_is_refused(change: dict[str, Any]) -> None:
    with pytest.raises(InvalidInputError):
        Provenance.from_json(ORIGIN | change)


@pytest.mark.parametrize("missing", ["subject", "predicate", "object"])
def test_missing_field_is_refused(missing: str) -> None:
    with pytest.raises(InvalidInputError, match=missing):
        Claim.from_json({k: v for k, v in FACT.items() if k != missing})


def test_plain_string_cannot_stand_in_for_a_source_type() -> None:
    wrong: Any = "SystemConfig"
    with pytest.raises(InvalidInputError):
        Provenance(source_type=wrong, source_id="s", attributed_to="ex:a", observed_at=T0)


def test_models_cannot_be_changed_after_creation() -> None:
    with pytest.raises(AttributeError):
        claim().object = "ex:evil"  # type: ignore[misc]


def test_same_moment_in_another_time_zone_gives_the_same_id() -> None:
    local = T0.astimezone(timezone(timedelta(hours=-5)))
    assert memory_id_for(claim(), prov(when=local)) == memory_id_for(claim(), prov())


def test_memory_survives_a_round_trip() -> None:
    from memory_citadel import ReasonCode, Status

    memory = Memory(
        id="mem-1",
        claim=claim(),
        provenance=prov(SourceType.AGENT_INFERENCE, derived_from=("mem-0",)),
        status=Status.ARCHIVED,
        rank=2,
        valid_from=T0,
        valid_until=datetime(2027, 1, 1, tzinfo=UTC),
        superseded_by="mem-2",
        reasons=(ReasonCode.EXPIRED,),
    )
    assert Memory.from_json(memory.to_json()) == memory


@pytest.mark.parametrize(
    "line",
    [
        'min_trust_rank = "0"',
        "min_trust_rank = 9",
        "min_trust_rank = true",
        'min_trust_rank = 3\ndirective_only = "yes"',
        "min_trust_rank = 3\ntime_to_live = 7",
        'min_trust_rank = 3\ntime_to_live = ""',
    ],
)
def test_malformed_policy_is_refused(line: str) -> None:
    text = f'[predicates."cit:p"]\nsingle_valued = true\nobject_kind = "literal"\n{line}\n'
    with pytest.raises(RegistryError):
        Registry.from_toml(text)
