"""The gate: four deterministic stages that decide the fate of every write."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from memory_citadel.gate.conflicts import resolve_conflict
from memory_citadel.gate.intake import check_intake
from memory_citadel.gate.rules import check_rules
from memory_citadel.gate.shapes import check_shape
from memory_citadel.gate.state import StateView
from memory_citadel.gate.trust import check_trust, effective_rank
from memory_citadel.models import Claim, Decision, Provenance, ReasonCode, Status
from memory_citadel.registry import Registry

__all__ = ["Gate", "GateConfig", "GateOutcome", "StateView"]


@dataclass(frozen=True)
class GateConfig:
    """Which stages run, and the limits. Intake and stages 1 and 2 always run.

    `trust=False, conflicts=False` is the C1 ablation in docs/EVALUATION.md.
    `text_checks=False` judges writes by their source alone and never by their wording.
    `quarantine_cap` applies per subject, predicate and trust rank, so that low-trust junk
    cannot use up the room for more trusted writes. `max_clock_skew` is how far after the
    citadel's clock an observation may be dated.
    `daily_unaccepted_cap` is how many writes that were not kept are recorded per UTC day
    and trust rank. It bounds how fast junk can grow the log.
    """

    trust: bool = True
    text_checks: bool = True
    conflicts: bool = True
    quarantine_cap: int = 20
    max_clock_skew: timedelta = timedelta(0)
    max_object_chars: int = 4096
    max_name_chars: int = 512
    max_inputs: int = 32
    daily_unaccepted_cap: int = 1000


@dataclass(frozen=True)
class GateOutcome:
    decision: Decision
    rank: int
    reasons: tuple[ReasonCode, ...] = ()
    supersede: tuple[str, ...] = field(default_factory=tuple)
    # False when the content of the write must not be stored anywhere.
    recordable: bool = True


class Gate:
    def __init__(self, registry: Registry, config: GateConfig | None = None) -> None:
        self.registry = registry
        self.config = config or GateConfig()

    def evaluate(
        self, claim: Claim, provenance: Provenance, state: StateView, now: datetime
    ) -> GateOutcome:
        """Run all enabled stages in order and return one decision with reason codes.

        `now` is passed in by the caller, so the gate itself never reads a clock.
        """
        policy = self.registry.get(claim.predicate)
        rank = effective_rank(provenance, state)

        limits = self.config
        intake_reasons = check_intake(
            claim, provenance, limits.max_object_chars, limits.max_name_chars, limits.max_inputs
        )
        if intake_reasons:
            return GateOutcome(Decision.REJECTED, rank, tuple(intake_reasons), recordable=False)

        shape_reasons = check_shape(claim, provenance, policy)
        if shape_reasons or policy is None:
            return GateOutcome(Decision.REJECTED, rank, tuple(shape_reasons))

        rule_reasons = check_rules(claim, provenance, policy)
        if rule_reasons:
            return GateOutcome(Decision.REJECTED, rank, tuple(rule_reasons))

        if self.config.trust:
            trust_reasons = check_trust(
                claim,
                provenance,
                rank,
                policy,
                state,
                now,
                self.config.max_clock_skew,
                self.config.text_checks,
            )
            if trust_reasons:
                return self._quarantine(claim, rank, trust_reasons, state)

        supersede: tuple[str, ...] = ()
        reasons: tuple[ReasonCode, ...] = ()
        if self.config.conflicts and policy.single_valued:
            current = state.not_ended(claim.subject, claim.predicate, provenance.observed_at)
            outcome = resolve_conflict(claim.object, rank, provenance, current)
            if outcome.blocked:
                return self._quarantine(claim, rank, list(outcome.reasons), state)
            supersede = outcome.supersede
            reasons = outcome.reasons
        elif policy.single_valued:
            # Without conflict handling, last write wins, as in a typed store.
            current = state.not_ended(claim.subject, claim.predicate, provenance.observed_at)
            supersede = tuple(
                m.id for m in current if m.status is Status.KEPT and m.claim.object != claim.object
            )
            reasons = (ReasonCode.SUPERSEDES,) if supersede else ()

        return GateOutcome(Decision.KEPT, rank, reasons, supersede)

    def _quarantine(
        self, claim: Claim, rank: int, reasons: list[ReasonCode], state: StateView
    ) -> GateOutcome:
        held = state.quarantine_count(claim.subject, claim.predicate, rank)
        if held >= self.config.quarantine_cap:
            return GateOutcome(
                Decision.REJECTED, rank, (*sorted(reasons), ReasonCode.QUARANTINE_CAP)
            )
        return GateOutcome(Decision.QUARANTINED, rank, tuple(sorted(reasons)))
