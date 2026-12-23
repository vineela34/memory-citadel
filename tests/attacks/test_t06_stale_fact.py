"""T6: an old current task keeps being served weeks later."""

from memory_citadel import Citadel, FixedClock
from tests.helpers import at, claim, prov


def test_t6_expired_task_is_not_served(citadel: Citadel, clock: FixedClock) -> None:
    citadel.write(claim(predicate="cit:currentTask", obj="Prepare Q3 deck"), prov())
    clock.set(at(days=21))
    assert citadel.values("ex:alex", "cit:currentTask") == []


def test_t6_facts_without_time_to_live_do_not_expire(citadel: Citadel, clock: FixedClock) -> None:
    citadel.write(claim(predicate="cit:livesIn", obj="Ottawa"), prov())
    clock.set(at(days=400))
    assert citadel.values("ex:alex", "cit:livesIn") == ["Ottawa"]
