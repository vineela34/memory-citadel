"""Stage 2: ontology rules. Mirrors the logic shapes in shapes/core.ttl. Failures reject."""

from __future__ import annotations

from memory_citadel.models import Claim, MemoryKind, Provenance, ReasonCode
from memory_citadel.registry import PredicatePolicy


def check_rules(claim: Claim, provenance: Provenance, policy: PredicatePolicy) -> list[ReasonCode]:
    """Decide whether the write breaks an ontology rule.

    Reason codes: PREDICATE_KIND_MISMATCH (cit:Fact and cit:Directive are disjoint, and
    only directive predicates may carry directives), WINDOW_INVALID.
    """
    reasons: list[ReasonCode] = []
    is_directive = claim.kind is MemoryKind.DIRECTIVE
    if is_directive != policy.directive_only:
        reasons.append(ReasonCode.PREDICATE_KIND_MISMATCH)
    if provenance.valid_until is not None and provenance.valid_until <= provenance.observed_at:
        reasons.append(ReasonCode.WINDOW_INVALID)
    return reasons
