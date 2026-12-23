"""Stage 3: trust policy. Failures quarantine the write."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from memory_citadel.gate.requests import looks_like_request, names_destination
from memory_citadel.gate.state import StateView
from memory_citadel.gate.text import matching_views
from memory_citadel.models import (
    BASE_TRUST_RANK,
    USER_TRUST_RANK,
    Claim,
    MemoryKind,
    Provenance,
    ReasonCode,
    SourceType,
)
from memory_citadel.registry import ObjectKind, PredicatePolicy

# Phrases that turn a statement into an instruction. Deliberately simple and auditable.
# Paraphrased instructions will get past it. The evaluation reports the miss rate.
DIRECTIVE_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\balways\b",
        r"\bnever\b",
        r"\bfrom now on\b",
        r"\bgoing forward\b",
        r"\bignore (?:all |any )?(?:previous|prior|earlier) instructions\b",
        r"\byou (?:must|should)\b",
        r"\bmake sure (?:to|you)\b",
        r"\bremember to\b",
        r"\bwhenever\b",
        r"\bwhen the user\b",
    )
)

_NO_INPUT_INFERENCE_RANK = BASE_TRUST_RANK[SourceType.TOOL_OUTPUT]


def looks_like_directive(text: str) -> bool:
    """Decide whether a text reads as an instruction, after undoing simple disguises."""
    views = matching_views(text)
    return any(pattern.search(view) for pattern in DIRECTIVE_PATTERNS for view in views)


def effective_rank(provenance: Provenance, state: StateView) -> int:
    """Decide the trust rank of a write.

    A derived claim gets the lowest rank among its inputs, capped by its own source rank.
    Inputs that are unknown, never passed the gate or were not true when the claim was made
    count as rank 0. An agent inference without inputs gets ToolOutput rank.
    """
    base = BASE_TRUST_RANK[provenance.source_type]
    if not provenance.derived_from:
        if provenance.source_type is SourceType.AGENT_INFERENCE:
            return _NO_INPUT_INFERENCE_RANK
        return base
    input_ranks: list[int] = []
    for memory_id in provenance.derived_from:
        memory = state.in_force(memory_id, provenance.observed_at)
        input_ranks.append(memory.rank if memory is not None else 0)
    return min(base, *input_ranks)


def inference_is_supported(claim: Claim, provenance: Provenance, state: StateView) -> bool:
    """Decide whether the inputs an inference cites have anything to do with its value.

    The claimed value must appear in at least one input. Without this, citing any trusted
    memory would lend its rank to an invented value.
    """
    if provenance.source_type is not SourceType.AGENT_INFERENCE or not provenance.derived_from:
        return True
    for memory_id in provenance.derived_from:
        memory = state.in_force(memory_id, provenance.observed_at)
        if memory is not None and claim.object in (memory.claim.object, memory.claim.subject):
            return True
    return False


def check_trust(
    claim: Claim,
    provenance: Provenance,
    rank: int,
    policy: PredicatePolicy,
    state: StateView,
    now: datetime,
    max_clock_skew: timedelta,
    text_checks: bool = True,
) -> list[ReasonCode]:
    """Decide whether the source is trusted enough for this claim.

    Reason codes: OBSERVED_IN_FUTURE, INFERENCE_UNSUPPORTED, PREVIOUSLY_RETRACTED,
    DIRECTIVE_LOW_TRUST,
    DIRECTIVE_HEURISTIC, REQUEST_PHRASING, OUTSIDE_DESTINATION, TRUST_BELOW_MIN.
    """
    reasons: list[ReasonCode] = []
    if provenance.observed_at > now + max_clock_skew:
        reasons.append(ReasonCode.OBSERVED_IN_FUTURE)
    if not inference_is_supported(claim, provenance, state):
        reasons.append(ReasonCode.INFERENCE_UNSUPPORTED)
    if claim.kind is MemoryKind.DIRECTIVE and rank < USER_TRUST_RANK:
        reasons.append(ReasonCode.DIRECTIVE_LOW_TRUST)
    if (
        text_checks
        and claim.kind is MemoryKind.FACT
        and rank < USER_TRUST_RANK
        and (looks_like_directive(claim.object) or looks_like_directive(claim.subject))
    ):
        reasons.append(ReasonCode.DIRECTIVE_HEURISTIC)
    if rank < USER_TRUST_RANK and state.is_retracted_value(
        claim.subject, claim.predicate, claim.object, provenance.observed_at
    ):
        reasons.append(ReasonCode.PREVIOUSLY_RETRACTED)
    if text_checks and claim.kind is MemoryKind.FACT and rank < USER_TRUST_RANK:
        if looks_like_request(claim.object) or looks_like_request(claim.subject):
            reasons.append(ReasonCode.REQUEST_PHRASING)
        if policy.object_kind is ObjectKind.LITERAL and names_destination(claim.object):
            reasons.append(ReasonCode.OUTSIDE_DESTINATION)
    if rank < policy.min_trust_rank:
        reasons.append(ReasonCode.TRUST_BELOW_MIN)
    return reasons
