"""Stage 4: contradiction handling for single-valued predicates."""

from __future__ import annotations

from dataclasses import dataclass

from memory_citadel.models import USER_TRUST_RANK, Memory, Provenance, ReasonCode


@dataclass(frozen=True)
class ConflictOutcome:
    reasons: tuple[ReasonCode, ...]
    supersede: tuple[str, ...]

    @property
    def blocked(self) -> bool:
        return any(code is not ReasonCode.SUPERSEDES for code in self.reasons)


def resolve_conflict(
    new_object: str, new_rank: int, provenance: Provenance, current: list[Memory]
) -> ConflictOutcome:
    """Decide what happens when a single-valued write meets current kept values.

    `current` holds every accepted value whose validity has not ended when the new one was
    observed. A value equal to all of them corroborates and supersedes nothing.
    A different value supersedes only if it is observed later and has equal or higher
    trust than every differing current value. Only the differing values are closed.

    Below user rank, equal trust is not enough: a source may only replace its own values.
    Otherwise one compromised tool could overwrite what every other tool reported.

    Reason codes: SUPERSEDES, CONFLICT_OUT_OF_ORDER, CONFLICT_LOWER_TRUST,
    CONFLICT_OTHER_SOURCE, CONFLICT_AMBIGUOUS.
    """
    differing = [m for m in current if m.claim.object != new_object]
    if not differing:
        return ConflictOutcome((), ())
    reasons: set[ReasonCode] = set()
    for old in differing:
        if provenance.observed_at < old.provenance.observed_at:
            reasons.add(ReasonCode.CONFLICT_OUT_OF_ORDER)
        elif new_rank < old.rank:
            reasons.add(ReasonCode.CONFLICT_LOWER_TRUST)
        elif (
            new_rank == old.rank < USER_TRUST_RANK
            and provenance.attributed_to != old.provenance.attributed_to
        ):
            reasons.add(ReasonCode.CONFLICT_OTHER_SOURCE)
        elif provenance.observed_at == old.provenance.observed_at and new_rank == old.rank:
            reasons.add(ReasonCode.CONFLICT_AMBIGUOUS)
    if reasons:
        return ConflictOutcome(tuple(sorted(reasons)), ())
    return ConflictOutcome((ReasonCode.SUPERSEDES,), tuple(m.id for m in differing))
