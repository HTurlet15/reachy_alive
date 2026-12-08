"""A stand-in for RobotState in detector tests, moving itself when told to."""

import math


class FakeRobot:
    """Moves itself during the given spans of time, and is still the rest of the time.

    A detector asks it whether a reading was disturbed, by the reading's
    perceived_at: tests then say when the robot moved, not reading by reading.
    """

    def __init__(self, moving_during: tuple[tuple[float, float], ...] = ()) -> None:
        """Move itself from each span's start, until just before its end; nothing sent yet."""
        self.moving_during = moving_during
        # The last pose sent: tests set it, as RobotController records it.
        self.last_commanded_pose = None

    def snapshot(self):
        """Return itself: it is both the store and its snapshot, as tests set it."""
        return self

    def is_moving_itself_at(self, perceived_at: float) -> bool:
        """Return whether perceived_at falls in a span when the robot moves itself."""
        return any(start <= perceived_at < end for start, end in self.moving_during)


STILL_ROBOT = FakeRobot()
ALWAYS_MOVING_ROBOT = FakeRobot(moving_during=((-math.inf, math.inf),))
