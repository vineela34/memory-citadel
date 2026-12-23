from __future__ import annotations

import sys
from pathlib import Path

import pytest

from memory_citadel import Citadel, FixedClock
from tests.helpers import at

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


@pytest.fixture
def clock() -> FixedClock:
    """Twelve hours after T0, so observations up to at(12) are in the past."""
    return FixedClock(at(12))


@pytest.fixture
def citadel(clock: FixedClock) -> Citadel:
    return Citadel(clock=clock)
