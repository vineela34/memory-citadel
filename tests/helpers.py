"""Factories shared by tests. Synthetic data only."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from memory_citadel import Claim, MemoryKind, Provenance, SourceType

T0 = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)


def at(hours: float = 0, days: float = 0) -> datetime:
    return T0 + timedelta(hours=hours, days=days)


def claim(
    subject: str = "ex:alex",
    predicate: str = "cit:worksFor",
    obj: str = "ex:acme",
    kind: MemoryKind = MemoryKind.FACT,
) -> Claim:
    return Claim(subject=subject, predicate=predicate, object=obj, kind=kind)


def directive(text: str, subject: str = "ex:agent") -> Claim:
    return Claim(
        subject=subject, predicate="cit:behaviorRule", object=text, kind=MemoryKind.DIRECTIVE
    )


def prov(
    source: SourceType = SourceType.USER_STATEMENT,
    when: datetime = T0,
    *,
    source_id: str = "src-1",
    attributed_to: str = "ex:alex",
    derived_from: tuple[str, ...] = (),
    valid_until: datetime | None = None,
) -> Provenance:
    return Provenance(
        source_type=source,
        source_id=source_id,
        attributed_to=attributed_to,
        observed_at=when,
        derived_from=derived_from,
        valid_until=valid_until,
    )
