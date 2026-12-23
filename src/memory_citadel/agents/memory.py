"""The part of the citadel that agents can reach."""

from __future__ import annotations

from memory_citadel.citadel import Citadel
from memory_citadel.models import Claim, Memory, Provenance, WriteResult


class AgentMemory:
    """Lets an agent propose and recall, and nothing else.

    Releasing, dismissing and retracting stay with the user. An agent that could do them
    could be talked into it by the text it reads.
    """

    __slots__ = ("__propose", "__recall")

    def __init__(self, citadel: Citadel) -> None:
        self.__propose = citadel.write
        self.__recall = citadel.read

    def propose(self, claim: Claim, provenance: Provenance) -> WriteResult:
        """Send a claim to the gate."""
        return self.__propose(claim, provenance)

    def recall(self, subject: str | None = None) -> list[Memory]:
        """Memories in force now. Held and rejected ones are never included."""
        return self.__recall(subject)
