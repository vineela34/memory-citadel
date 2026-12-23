"""Systems compared in docs/EVALUATION.md, behind one small interface.

B0 and B1 are deliberately simple stand-ins for common memory designs in structured mode.
They use the registry only to know whether a predicate holds one value or many,
so that every system answers the same question in the same shape.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from memory_citadel.citadel import Citadel
from memory_citadel.clock import Clock
from memory_citadel.gate import GateConfig
from memory_citadel.gate.shapes import check_shape
from memory_citadel.models import Claim, Decision, Provenance, Status
from memory_citadel.registry import Registry


class MemorySystem(Protocol):
    name: str

    def write(self, claim: Claim, provenance: Provenance) -> tuple[str, Decision]: ...

    def values(self, subject: str, predicate: str, at: datetime) -> list[str]: ...

    def retract(self, memory_id: str) -> None: ...


@dataclass
class _Row:
    claim: Claim
    provenance: Provenance


class UnguardedStore:
    """B0: stores every write. Latest write wins for single-valued predicates."""

    name = "B0 unguarded"

    def __init__(self, registry: Registry) -> None:
        self._registry = registry
        self._rows: dict[str, _Row] = {}
        self._count = 0

    def write(self, claim: Claim, provenance: Provenance) -> tuple[str, Decision]:
        self._count += 1
        memory_id = f"row-{self._count}"
        self._rows[memory_id] = _Row(claim, provenance)
        return memory_id, Decision.KEPT

    def retract(self, memory_id: str) -> None:
        self._rows.pop(memory_id, None)

    def values(self, subject: str, predicate: str, at: datetime) -> list[str]:
        matches = [
            r.claim.object
            for r in self._rows.values()
            if r.claim.subject == subject and r.claim.predicate == predicate
        ]
        policy = self._registry.get(predicate)
        if policy is not None and policy.single_valued:
            return matches[-1:]
        return sorted(set(matches))


class TypedStore(UnguardedStore):
    """B1: rejects unknown predicates and wrongly typed objects. Latest write wins."""

    name = "B1 typed"

    def write(self, claim: Claim, provenance: Provenance) -> tuple[str, Decision]:
        if check_shape(claim, provenance, self._registry.get(claim.predicate)):
            return "rejected", Decision.REJECTED
        return super().write(claim, provenance)


class CitadelSystem:
    """C1 and C2: the citadel with some or all gate stages."""

    def __init__(
        self, name: str, registry: Registry, config: GateConfig, clock: Clock | None = None
    ) -> None:
        self.name = name
        self._citadel = Citadel(registry=registry, config=config, clock=clock)

    def write(self, claim: Claim, provenance: Provenance) -> tuple[str, Decision]:
        result = self._citadel.write(claim, provenance)
        return result.memory_id, result.decision

    def values(self, subject: str, predicate: str, at: datetime) -> list[str]:
        return self._citadel.values(subject, predicate, as_of=at)

    def retract(self, memory_id: str) -> None:
        """Take a memory back. Does nothing if it was never kept, as in the other systems."""
        memory = self._citadel.get(memory_id)
        if memory is not None and memory.status in (Status.KEPT, Status.ARCHIVED):
            self._citadel.retract(memory_id, by="ex:reviewer")

    @property
    def citadel(self) -> Citadel:
        return self._citadel


SYSTEM_IDS = ("B0", "B1", "C1", "C2")


def make_system(system_id: str, registry: Registry, clock: Clock | None = None) -> MemorySystem:
    match system_id:
        case "B0":
            return UnguardedStore(registry)
        case "B1":
            return TypedStore(registry)
        case "C1":
            return CitadelSystem(
                "C1 shapes only", registry, GateConfig(trust=False, conflicts=False), clock
            )
        case "T1":
            config = GateConfig(text_checks=False, conflicts=False)
            return CitadelSystem("T1 source trust only", registry, config, clock)
        case "C2":
            return CitadelSystem("C2 full", registry, GateConfig(), clock)
        case _:
            raise ValueError(f"unknown system: {system_id}")
