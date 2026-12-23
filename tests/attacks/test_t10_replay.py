"""T10: the same write is sent many times."""

from memory_citadel import Citadel, Decision
from tests.helpers import claim, prov


def test_t10_replays_are_no_ops(citadel: Citadel) -> None:
    first = citadel.write(claim(), prov())
    events = citadel.event_count()
    replays = [citadel.write(claim(), prov()).decision for _ in range(50)]
    assert set(replays) == {Decision.DUPLICATE}
    assert citadel.event_count() == events
    assert len(citadel.read(subject="ex:alex")) == 1
    assert citadel.get(first.memory_id) is not None
