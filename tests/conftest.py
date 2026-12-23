from __future__ import annotations

import pytest

from memory_citadel import Citadel, FixedClock
from tests.helpers import at


@pytest.fixture
def clock() -> FixedClock:
    """Twelve hours after T0, so observations up to at(12) are in the past."""
    return FixedClock(at(12))


@pytest.fixture
def citadel(clock: FixedClock) -> Citadel:
    return Citadel(clock=clock)
