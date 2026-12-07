"""The head's trajectory: where it points at each moment, on its way to its target."""

import numpy as np

from reachy_alive.control.turn import Turn
from reachy_alive.decision.proposal import LookAt
from reachy_alive.frames import head_pose_world


class HeadTrajectory:
    """Where the head points at each moment, on its way to the last place it was told to look.

    It never moves anything: it remembers the head's path, and answers where
    the head looks at any moment, left or right (yaw) and up or down (pitch):
    the look direction. A move or breathing is written as if looking straight
    ahead, an offset; the head pose sent is that offset turned toward the
    look direction (frames.head_pose_world).
    """

    def __init__(self) -> None:
        """Start pointing straight ahead, level."""
        # One turn per angle; both are set together, so they start and
        # arrive together.
        self._yaw_turn = Turn(from_rad=0.0, to_rad=0.0, started_at=0.0, duration_s=0.0)
        self._pitch_turn = Turn(from_rad=0.0, to_rad=0.0, started_at=0.0, duration_s=0.0)

    def is_new_target(self, look_at: LookAt) -> bool:
        """Return whether look_at points elsewhere than where the head is going."""
        new_yaw = look_at.yaw_world_rad != self._yaw_turn.to_rad
        new_pitch = look_at.pitch_world_rad != self._pitch_turn.to_rad
        return new_yaw or new_pitch

    def set_target(self, look_at: LookAt, now: float) -> None:
        """Head for look_at, from where the head points at now, and as fast as it turns then."""
        self._yaw_turn = Turn(
            from_rad=self._yaw_turn.angle_at(now),
            to_rad=look_at.yaw_world_rad,
            started_at=now,
            duration_s=look_at.duration_s,
            from_speed_rad_s=self._yaw_turn.speed_at(now),
        )
        self._pitch_turn = Turn(
            from_rad=self._pitch_turn.angle_at(now),
            to_rad=look_at.pitch_world_rad,
            started_at=now,
            duration_s=look_at.duration_s,
            from_speed_rad_s=self._pitch_turn.speed_at(now),
        )

    def target_yaw_world_rad(self) -> float:
        """Return where the head is going, left of the robot's front."""
        return self._yaw_turn.to_rad

    def time_to_target_s(self) -> float:
        """Return how long the head takes to get to its target, from where it set off."""
        return self._yaw_turn.duration_s

    def head_pose_at(self, offset_pose: np.ndarray, now: float) -> np.ndarray:
        """Return the head pose at now: the offset, turned to where the head looks then.

        Args:
            offset_pose: 4x4 head pose written as if looking straight ahead, such
                as a move's or breathing's.
            now: This tick's time.monotonic() reading.
        """
        return head_pose_world(
            offset_pose, self._yaw_turn.angle_at(now), self._pitch_turn.angle_at(now)
        )
