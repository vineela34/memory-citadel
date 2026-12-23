"""memory-citadel: ontology-gated, resilient long-term memory for AI agents."""

from memory_citadel.citadel import Citadel
from memory_citadel.clock import FixedClock, SystemClock
from memory_citadel.gate import GateConfig
from memory_citadel.models import (
    Claim,
    Decision,
    Memory,
    MemoryKind,
    Provenance,
    ReasonCode,
    SourceType,
    Status,
    WriteResult,
)

__version__ = "0.1.0"

__all__ = [
    "Citadel",
    "Claim",
    "Decision",
    "FixedClock",
    "GateConfig",
    "Memory",
    "MemoryKind",
    "Provenance",
    "ReasonCode",
    "SourceType",
    "Status",
    "SystemClock",
    "WriteResult",
    "__version__",
]
