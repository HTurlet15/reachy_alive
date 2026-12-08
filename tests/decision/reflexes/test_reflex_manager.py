"""Unit tests for ReflexManager: the most urgent reflex that reacts wins."""

from reachy_alive.decision.proposal import LookAt, Proposal
from reachy_alive.decision.reflexes.reflex_manager import ReflexManager
from reachy_alive.state.state import State

SNAPSHOT = State().snapshot()

LOOK_LEFT = Proposal(
    source="look", look_at=LookAt(yaw_world_rad=0.5, pitch_world_rad=0.0, duration_s=1.0)
)
LOOK_RIGHT = Proposal(
    source="other look", look_at=LookAt(yaw_world_rad=-0.5, pitch_world_rad=0.0, duration_s=1.0)
)


class Reflex:
    """A reflex that proposes the same thing on every tick, and counts how often it was asked."""

    def __init__(self, proposal):
        self.proposal = proposal
        self.asked = 0

    def propose(self, snapshot, now):
        self.asked += 1
        return self.proposal


def test_without_reflexes_nothing_is_proposed():
    assert ReflexManager([]).propose(SNAPSHOT, now=1.0) is None


def test_the_first_reflex_that_reacts_wins():
    quiet, urgent, basic = Reflex(None), Reflex(LOOK_LEFT), Reflex(LOOK_RIGHT)

    proposal = ReflexManager([quiet, urgent, basic]).propose(SNAPSHOT, now=1.0)

    assert proposal is LOOK_LEFT
    assert basic.asked == 0  # asked again on the next tick
