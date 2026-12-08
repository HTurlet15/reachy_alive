"""A stand-in for RobotState in detector tests, moving itself when told to."""

import math

import numpy as np

from reachy_alive.control.commands import MeasuredPose


class FakeRobot:
    """Moves itself during the given spans of time, and is still the rest of the time.

    A detector asks it whether a reading was disturbed, by the reading's
    perceived_at: tests then say when the robot moved, not reading by reading.
    Its head was measured at head_pose at every instant, straight ahead by default.
    """

    def __init__(
        self, moving_during: tuple[tuple[float, float], ...] = (), head_pose=None
    ) -> None:
        """Move itself from each span's start, until just before its end; nothing sent yet."""
        self.moving_during = moving_during
        self.head_pose = np.eye(4) if head_pose is None else head_pose
        # Never empty: a detector falls back on the latest pose measured.
        self.measured_poses = (MeasuredPose(at=0.0, T_world_head=self.head_pose),)
        # The last pose sent: tests set it, as RobotController records it.
        self.last_commanded_pose = None

    def snapshot(self):
        """Return itself: it is both the store and its snapshot, as tests set it."""
        return self

    def measured_pose_at(self, at: float) -> MeasuredPose:
        """Return the head measured at head_pose, whatever the instant."""
        return MeasuredPose(at=at, T_world_head=self.head_pose)

    def is_moving_itself_at(self, perceived_at: float) -> bool:
        """Return whether perceived_at falls in a span when the robot moves itself."""
        return any(start <= perceived_at < end for start, end in self.moving_during)


STILL_ROBOT = FakeRobot()
ALWAYS_MOVING_ROBOT = FakeRobot(moving_during=((-math.inf, math.inf),))
