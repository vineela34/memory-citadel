"""The read-only view of stored memories that the gate needs."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from memory_citadel.models import Memory


class StateView(Protocol):
    def in_force(self, memory_id: str, at: datetime) -> Memory | None:
        """The memory if it passed the gate and was true at `at`, otherwise None."""
        ...

    def not_ended(self, subject: str, predicate: str, at: datetime) -> list[Memory]:
        """Memories that passed the gate and whose validity ends after `at`, or never.

        Includes archived ones, so the answer does not depend on whether `sweep` has run.
        """
        ...

    def is_retracted_value(self, subject: str, predicate: str, value: str, at: datetime) -> bool:
        """Whether this value was taken back and nothing in force at `at` supports it."""
        ...

    def quarantine_count(self, subject: str, predicate: str, rank: int) -> int:
        """Held writes for a subject and predicate that came in at this trust rank."""
        ...
