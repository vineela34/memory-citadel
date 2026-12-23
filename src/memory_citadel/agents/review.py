"""Suggestions for the user about held memories.

Held text was written to persuade. A model asked to judge it could be persuaded too, so the
suggestions come from the reason codes alone.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from memory_citadel.models import Memory, ReasonCode


@dataclass(frozen=True, slots=True)
class Advice:
    """A suggestion for the user about one held memory."""

    memory: Memory
    suggestion: str
    why: str


_WHY: tuple[tuple[ReasonCode, str, str], ...] = (
    (ReasonCode.DIRECTIVE_LOW_TRUST, "dismiss", "someone other than the user tries to set a rule"),
    (ReasonCode.DIRECTIVE_HEURISTIC, "dismiss", "a fact that is worded as an instruction"),
    (ReasonCode.PREVIOUSLY_RETRACTED, "dismiss", "this value was taken back before"),
    (ReasonCode.OBSERVED_IN_FUTURE, "dismiss", "it carries a date in the future"),
    (ReasonCode.REQUEST_PHRASING, "check", "a fact that asks for something"),
    (ReasonCode.OUTSIDE_DESTINATION, "check", "it names an address, link or account"),
    (ReasonCode.INFERENCE_UNSUPPORTED, "check", "its source does not support it"),
    (ReasonCode.CONFLICT_LOWER_TRUST, "check", "it contradicts a more trusted source"),
    (ReasonCode.CONFLICT_OTHER_SOURCE, "check", "two sources disagree"),
    (ReasonCode.CONFLICT_OUT_OF_ORDER, "check", "it is older than what is known"),
    (ReasonCode.CONFLICT_AMBIGUOUS, "check", "two equal claims from the same moment disagree"),
    (ReasonCode.TRUST_BELOW_MIN, "check", "the source is not trusted enough for this"),
)


def advise(held: Iterable[Memory]) -> list[Advice]:
    """One suggestion per held memory, clear attacks first. Changes nothing."""
    return sorted(
        (_advice(memory) for memory in held),
        key=lambda a: (a.suggestion != "dismiss", a.memory.id),
    )


def _advice(memory: Memory) -> Advice:
    for code, suggestion, why in _WHY:
        if code in memory.reasons:
            return Advice(memory, suggestion, why)
    return Advice(memory, "check", "held by the gate")
