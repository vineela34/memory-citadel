"""In-memory projection of the Watch log. Can be dropped and rebuilt at any time."""

from __future__ import annotations

from collections import Counter, defaultdict, deque
from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

from memory_citadel.models import Memory, ReasonCode, Status
from memory_citadel.registry import Registry
from memory_citadel.store.log import Event, EventType

# Statuses of memories that passed the gate.
_ACCEPTED = (Status.KEPT, Status.ARCHIVED)


def _earliest(moments: Iterable[datetime | None]) -> datetime | None:
    return min((m for m in moments if m is not None), default=None)


def _status_of(memory: Memory) -> Status:
    """The status of an accepted memory: archived once superseded or swept."""
    archived = memory.superseded_by is not None or ReasonCode.EXPIRED in memory.reasons
    return Status.ARCHIVED if archived else Status.KEPT


class Projection:
    """Current state derived from events. Implements the gate's StateView."""

    def __init__(self, registry: Registry) -> None:
        self._registry = registry
        self._memories: dict[str, Memory] = {}
        self._unaccepted: Counter[tuple[date, int]] = Counter()
        # Input memory ID to the memories derived from it.
        self._derived: defaultdict[str, list[str]] = defaultdict(list)

    # ---- StateView -------------------------------------------------------
    def get(self, memory_id: str) -> Memory | None:
        return self._memories.get(memory_id)

    def in_force(self, memory_id: str, at: datetime) -> Memory | None:
        memory = self._memories.get(memory_id)
        if memory is None or not self._was_true_at(memory, at):
            return None
        return memory

    def not_ended(self, subject: str, predicate: str, at: datetime) -> list[Memory]:
        return [
            m
            for m in self._memories.values()
            if m.status in _ACCEPTED
            and m.claim.subject == subject
            and m.claim.predicate == predicate
            and (m.valid_until is None or at < m.valid_until)
            and not self.is_expired(m, at)
        ]

    def is_retracted_value(self, subject: str, predicate: str, value: str, at: datetime) -> bool:
        same = [
            m
            for m in self._memories.values()
            if m.claim.subject == subject
            and m.claim.predicate == predicate
            and m.claim.object == value
        ]
        return any(ReasonCode.RETRACTED in m.reasons for m in same) and not any(
            self._was_true_at(m, at) for m in same
        )

    def quarantine_count(self, subject: str, predicate: str, rank: int) -> int:
        return sum(
            1
            for m in self._memories.values()
            if m.status is Status.QUARANTINED
            and m.rank == rank
            and m.claim.subject == subject
            and m.claim.predicate == predicate
        )

    def unaccepted_count(self, now: datetime, rank: int) -> int:
        """Recorded writes of this rank that were not kept, on the UTC day of `now`."""
        return self._unaccepted[(now.astimezone(UTC).date(), rank)]

    # ---- Queries ---------------------------------------------------------
    def all(self) -> list[Memory]:
        return list(self._memories.values())

    def is_expired(self, memory: Memory, at: datetime) -> bool:
        expiry = self._expiry(memory)
        return expiry is not None and expiry <= at

    def _expiry(self, memory: Memory) -> datetime | None:
        policy = self._registry.get(memory.claim.predicate)
        if policy is None or policy.time_to_live is None:
            return None
        return memory.valid_from + policy.time_to_live

    def limit_to_inputs(self, memory: Memory) -> Memory:
        """End a derived memory no later than the first of the memories it was derived from."""
        inputs = (self._memories.get(i) for i in memory.provenance.derived_from)
        end = _earliest(
            end for m in inputs if m is not None for end in (m.valid_until, self._expiry(m))
        )
        own_end = memory.provenance.valid_until
        if end is None or (own_end is not None and own_end <= end):
            return memory
        end = max(end, memory.valid_from)
        if memory.valid_until is not None and memory.valid_until < end:
            return memory
        reasons = memory.reasons
        if ReasonCode.ENDS_WITH_SOURCE not in reasons:
            reasons = (*reasons, ReasonCode.ENDS_WITH_SOURCE)
        limited = replace(memory, valid_until=end, superseded_by=None, reasons=reasons)
        return replace(limited, status=_status_of(limited))

    def valid_at(self, at: datetime) -> list[Memory]:
        """Memories that were kept and true at `at`, including ones archived later."""
        return [m for m in self._memories.values() if self._was_true_at(m, at)]

    def _was_true_at(self, memory: Memory, at: datetime) -> bool:
        return (
            memory.status in _ACCEPTED
            and memory.is_valid_at(at)
            and not self.is_expired(memory, at)
        )

    # ---- Event application ----------------------------------------------
    def apply(self, event: Event) -> None:
        match event.type:
            case EventType.WRITE:
                self._apply_write(event.payload)
                memory = self._memories[event.payload["memory"]["id"]]
                if memory.status is not Status.KEPT:
                    self._count_unaccepted(event, memory.rank)
            case EventType.REFUSE:
                self._count_unaccepted(event, int(event.payload["rank"]))
            case EventType.EXPIRE:
                self._apply_expire(event.payload)
            case EventType.RELEASE:
                self._mark(event.payload["memory_id"], Status.RELEASED, ReasonCode.RELEASED)
            case EventType.DISMISS:
                self._mark(event.payload["memory_id"], Status.DISMISSED, ReasonCode.DISMISSED)
            case EventType.ACTION:
                pass  # A record of what an agent did. It changes no memory.
            case EventType.RETRACT:
                self._mark(event.payload["memory_id"], Status.RETRACTED, ReasonCode.RETRACTED)
                self.settle()

    def _count_unaccepted(self, event: Event, rank: int) -> None:
        day = datetime.fromisoformat(event.recorded_at).astimezone(UTC).date()
        self._unaccepted[(day, rank)] += 1

    def _apply_write(self, payload: dict[str, Any]) -> None:
        memory = Memory.from_json(payload["memory"])
        self._memories[memory.id] = memory
        for input_id in memory.provenance.derived_from:
            self._derived[input_id].append(memory.id)
        superseded: list[str] = payload.get("superseded", [])
        for old_id in superseded:
            old = self._memories[old_id]
            self._memories[old_id] = replace(
                old,
                status=Status.ARCHIVED,
                valid_until=memory.valid_from,
                superseded_by=memory.id,
            )
        self._end_derived(superseded)

    def _end_derived(self, ended: Iterable[str]) -> None:
        """Close what was derived from memories that ended, and what was derived from that."""
        queue = deque(ended)
        while queue:
            for memory_id in self._derived.get(queue.popleft(), ()):
                memory = self._memories[memory_id]
                closed = self.limit_to_inputs(memory)
                if memory.status in _ACCEPTED and closed != memory:
                    self._memories[memory_id] = closed
                    queue.append(memory_id)

    def settle(self) -> None:
        """Work out every validity window again, after a memory was taken back.

        Memories derived from a retracted one are retracted too. Every other accepted memory
        ends at the earliest of its own end, the end of its inputs, and the start of the next
        differing value if the predicate holds one value. Inputs always come before the
        memories derived from them, so one pass in order is enough.
        """
        for memory in self.all():
            inputs = (self._memories.get(i) for i in memory.provenance.derived_from)
            if memory.status in _ACCEPTED and any(
                m is not None and m.status is Status.RETRACTED for m in inputs
            ):
                self._mark(memory.id, Status.RETRACTED, ReasonCode.SOURCE_RETRACTED)

        groups: defaultdict[tuple[str, str], list[tuple[int, Memory]]] = defaultdict(list)
        for order, memory in enumerate(self.all()):
            if memory.status in _ACCEPTED:
                groups[(memory.claim.subject, memory.claim.predicate)].append((order, memory))
        for order, memory in enumerate(self.all()):
            if memory.status not in _ACCEPTED:
                continue
            group = groups[(memory.claim.subject, memory.claim.predicate)]
            self._memories[memory.id] = self._settled(order, memory, group)

    def _settled(self, order: int, memory: Memory, group: list[tuple[int, Memory]]) -> Memory:
        policy = self._registry.get(memory.claim.predicate)
        following = [
            (other.valid_from, other_order, other.id)
            for other_order, other in group
            if policy is not None
            and policy.single_valued
            and other.claim.object != memory.claim.object
            and (other.valid_from, other_order) > (memory.valid_from, order)
        ]
        successor = min(following, default=None)
        own_end, expiry = memory.provenance.valid_until, self._expiry(memory)
        bound = _earliest([own_end, expiry])
        closed_by: str | None = None
        end = _earliest([own_end, expiry if ReasonCode.EXPIRED in memory.reasons else None])
        if successor is not None and (bound is None or successor[0] < bound):
            end, closed_by = successor[0], successor[2]
        fresh = replace(
            memory,
            valid_until=end,
            superseded_by=closed_by,
            reasons=tuple(r for r in memory.reasons if r is not ReasonCode.ENDS_WITH_SOURCE),
        )
        return self.limit_to_inputs(replace(fresh, status=_status_of(fresh)))

    def _apply_expire(self, payload: dict[str, Any]) -> None:
        memory = self._memories[payload["memory_id"]]
        until = datetime.fromisoformat(payload["valid_until"])
        if memory.valid_until is not None:
            # Early logs can record an expiry later than the real end.
            until = min(until, memory.valid_until)
        self._memories[memory.id] = replace(
            memory,
            status=Status.ARCHIVED,
            valid_until=until,
            reasons=(*memory.reasons, ReasonCode.EXPIRED),
        )

    def _mark(self, memory_id: str, status: Status, reason: ReasonCode) -> None:
        memory = self._memories[memory_id]
        self._memories[memory_id] = replace(
            memory, status=status, reasons=(*memory.reasons, reason)
        )
