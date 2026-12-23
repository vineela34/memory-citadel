"""The public facade: write, read, quarantine review, release, sweep and rebuild."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from memory_citadel.clock import Clock, SystemClock
from memory_citadel.errors import (
    InvalidInputError,
    NotKeptError,
    NotQuarantinedError,
    UnknownMemoryError,
)
from memory_citadel.export import to_turtle
from memory_citadel.gate import Gate, GateConfig
from memory_citadel.gate.intake import contains_secret
from memory_citadel.models import (
    REFUSED_ID,
    Claim,
    Decision,
    Memory,
    Provenance,
    ReasonCode,
    SourceType,
    Status,
    WriteResult,
    memory_id_for,
)
from memory_citadel.registry import Registry
from memory_citadel.store.log import EventType, WatchLog
from memory_citadel.store.projection import Projection

_STATUS_FOR: dict[Decision, Status] = {
    Decision.KEPT: Status.KEPT,
    Decision.QUARANTINED: Status.QUARANTINED,
    Decision.REJECTED: Status.REJECTED,
}


class Citadel:
    def __init__(
        self,
        log_path: str | Path = ":memory:",
        *,
        registry: Registry | None = None,
        config: GateConfig | None = None,
        clock: Clock | None = None,
        log_key: bytes | None = None,
        expected_head: str | None = None,
    ) -> None:
        self.registry = registry or Registry.default()
        self.gate = Gate(self.registry, config)
        self.clock: Clock = clock or SystemClock()
        self._log = WatchLog(log_path, log_key)
        self._projection = Projection(self.registry)
        try:
            self.rebuild(expected_head)
        except BaseException:
            self._log.close()
            raise

    @classmethod
    def open(
        cls,
        directory: str | Path,
        *,
        registry: Registry | None = None,
        config: GateConfig | None = None,
        clock: Clock | None = None,
        log_key: bytes | None = None,
        expected_head: str | None = None,
    ) -> Citadel:
        """Open or create a citadel whose Watch log lives in `directory`.

        `log_key` (32 bytes or more) turns the log's hash chain into an HMAC. Keep it away
        from the log. `expected_head` is an earlier `log_head()` the log must still contain.
        Raises LogIntegrityError if the log does not verify.
        """
        path = Path(directory)
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        return cls(
            path / "watch.sqlite",
            registry=registry,
            config=config,
            clock=clock,
            log_key=log_key,
            expected_head=expected_head,
        )

    # ---- Writes ----------------------------------------------------------
    def write(self, claim: Claim, provenance: Provenance) -> WriteResult:
        """Send a claim through the gate and record the decision in the Watch log.

        Credentials and oversized writes are refused without recording their content. Once
        the daily budget for writes that are not kept is used up, further ones are refused.
        """
        memory_id = memory_id_for(claim, provenance)
        if self._projection.get(memory_id) is not None:
            return WriteResult(
                memory_id=memory_id, decision=Decision.DUPLICATE, reasons=(ReasonCode.DUPLICATE,)
            )
        outcome = self.gate.evaluate(claim, provenance, self._projection, self.clock.now())
        if outcome.decision is not Decision.KEPT:
            used = self._projection.unaccepted_count(self.clock.now(), outcome.rank)
            if used >= self.gate.config.daily_unaccepted_cap:
                reasons = (*outcome.reasons, ReasonCode.LOG_BUDGET)
                record = used == self.gate.config.daily_unaccepted_cap
                return self._refuse(provenance, outcome.rank, reasons, record=record)
        if not outcome.recordable:
            return self._refuse(provenance, outcome.rank, outcome.reasons)
        memory = Memory(
            id=memory_id,
            claim=claim,
            provenance=provenance,
            status=_STATUS_FOR[outcome.decision],
            rank=outcome.rank,
            valid_from=provenance.observed_at,
            valid_until=provenance.valid_until,
            reasons=outcome.reasons,
        )
        if outcome.decision is Decision.KEPT:
            memory = self._projection.limit_to_inputs(memory)
        self._append(
            EventType.WRITE,
            {
                "memory": memory.to_json(),
                "superseded": list(outcome.supersede),
            },
        )
        return WriteResult(
            memory_id=memory_id,
            decision=outcome.decision,
            reasons=memory.reasons,
            superseded=outcome.supersede,
        )

    def release(self, memory_id: str, reviewer: str) -> WriteResult:
        """Re-submit a quarantined claim through the gate as a statement by the reviewer."""
        memory = self._require(memory_id)
        if memory.status is not Status.QUARANTINED:
            raise NotQuarantinedError(memory_id)
        now = self.clock.now()
        provenance = Provenance(
            source_type=SourceType.USER_STATEMENT,
            source_id=f"release:{memory_id}",
            attributed_to=reviewer,
            observed_at=now,
        )
        result = self.write(memory.claim, provenance)
        if result.memory_id != REFUSED_ID:
            # Marked only after the new write is recorded, so a refusal loses nothing.
            self._append(EventType.RELEASE, {"memory_id": memory_id, "reviewer": reviewer})
        return result

    def dismiss(self, memory_id: str, by: str) -> None:
        """Turn down a quarantined memory. It leaves the review list and frees its place."""
        self._check_reviewer(by)
        if self._require(memory_id).status is not Status.QUARANTINED:
            raise NotQuarantinedError(memory_id)
        self._append(EventType.DISMISS, {"memory_id": memory_id, "by": by})

    def retract(self, memory_id: str, by: str) -> tuple[str, ...]:
        """Take back a memory that passed the gate, as if it had never been kept.

        Everything derived from it goes too, and a value it replaced comes back. Sources
        below user rank cannot add the same value again. Returns the retracted memory IDs.
        The text stays in the Watch log. Offer this to the user, never to the agent.
        """
        self._check_reviewer(by)
        if self._require(memory_id).status not in (Status.KEPT, Status.ARCHIVED):
            raise NotKeptError(memory_id)
        before = {m.id for m in self._projection.all() if m.status is Status.RETRACTED}
        self._append(EventType.RETRACT, {"memory_id": memory_id, "by": by})
        return tuple(
            m.id
            for m in self._projection.all()
            if m.status is Status.RETRACTED and m.id not in before
        )

    def record_action(self, tool: str, allowed: bool, codes: list[str]) -> None:
        """Note a tool call of an agent in the Watch log, without its input."""
        self._append(EventType.ACTION, {"tool": tool, "allowed": allowed, "codes": codes})

    def sweep(self) -> list[str]:
        """Move kept memories past their time to live into the Archive."""
        now = self.clock.now()
        expired: list[str] = []
        for memory in self._projection.all():
            if memory.status is Status.KEPT and self._projection.is_expired(memory, now):
                policy = self.registry.get(memory.claim.predicate)
                if policy is None or policy.time_to_live is None:
                    continue
                until = memory.valid_from + policy.time_to_live
                if memory.valid_until is not None:
                    until = min(until, memory.valid_until)
                self._append(
                    EventType.EXPIRE, {"memory_id": memory.id, "valid_until": until.isoformat()}
                )
                expired.append(memory.id)
        return expired

    # ---- Reads -----------------------------------------------------------
    def read(
        self,
        subject: str | None = None,
        predicate: str | None = None,
        as_of: datetime | None = None,
    ) -> list[Memory]:
        """Return memories that were kept and true at `as_of` (default: now)."""
        moment = as_of or self.clock.now()
        return sorted(
            (
                m
                for m in self._projection.valid_at(moment)
                if (subject is None or m.claim.subject == subject)
                and (predicate is None or m.claim.predicate == predicate)
            ),
            key=lambda m: (m.claim.subject, m.claim.predicate, m.valid_from, m.id),
        )

    def values(self, subject: str, predicate: str, as_of: datetime | None = None) -> list[str]:
        """Distinct current object values for a subject and predicate."""
        return sorted({m.claim.object for m in self.read(subject, predicate, as_of)})

    def quarantine(self) -> list[Memory]:
        return [m for m in self._projection.all() if m.status is Status.QUARANTINED]

    def get(self, memory_id: str) -> Memory | None:
        return self._projection.get(memory_id)

    def all_memories(self) -> list[Memory]:
        return sorted(self._projection.all(), key=lambda m: m.id)

    # ---- Maintenance -----------------------------------------------------
    def rebuild(self, expected_head: str | None = None) -> None:
        """Verify and replay the Watch log, then replace the projection.

        Raises LogIntegrityError and keeps the current state if the log does not verify.
        """
        projection = Projection(self.registry)
        head = self._log.head if expected_head is None else expected_head
        for event in self._log.replay(head):
            projection.apply(event)
        self._projection = projection

    def log_head(self) -> str:
        """The end of the Watch log. Save it elsewhere to detect a log that was cut short."""
        return self._log.head

    def export_turtle(self) -> str:
        return to_turtle(self._projection.all())

    def event_count(self) -> int:
        return self._log.count()

    def close(self) -> None:
        self._log.close()

    # ---- Internals -------------------------------------------------------
    def _append(self, event_type: EventType, payload: dict[str, object]) -> None:
        recorded_at = self.clock.now().isoformat()
        self._projection.apply(self._log.append(event_type, payload, recorded_at))

    def _refuse(
        self,
        provenance: Provenance,
        rank: int,
        reasons: tuple[ReasonCode, ...],
        *,
        record: bool = True,
    ) -> WriteResult:
        """Refuse a write. The log gets the reasons and the source type, never the content."""
        if record:
            self._append(
                EventType.REFUSE,
                {
                    "reasons": [code.value for code in reasons],
                    "source_type": provenance.source_type.value,
                    "rank": rank,
                },
            )
        return WriteResult(memory_id=REFUSED_ID, decision=Decision.REJECTED, reasons=reasons)

    def _check_reviewer(self, by: str) -> None:
        if not by.strip() or len(by) > self.gate.config.max_name_chars:
            raise InvalidInputError("the reviewer name is blank or too long")
        if contains_secret(by):
            raise InvalidInputError("the reviewer name looks like a credential")

    def _require(self, memory_id: str) -> Memory:
        memory = self._projection.get(memory_id)
        if memory is None:
            raise UnknownMemoryError(memory_id)
        return memory
