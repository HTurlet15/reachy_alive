"""The head's trajectory: where it points at each moment, on its way to its target."""

import numpy as np

from reachy_alive.brain.basal_ganglia.proposal import LookAt
from reachy_alive.brain.cerebellum.turn import Turn


class HeadTrajectory:
    """Where the head points at each moment, on its way to the last place it was told to look.

    It never moves anything: it remembers the head's path, and answers where
    the head points at any moment, left or right (yaw) and up or down
    (pitch). With that answer, it rewrites a head pose from one frame to the
    other: local, the frame a move or breathing is written in (straight
    ahead, level), and world, the robot's fixed frame, the one the SDK
    expects.
    """

    def __init__(self) -> None:
        """Start pointing straight ahead, level."""
        # One turn per angle; both are set together, so they start and
        # arrive together.
        self._yaw_turn = Turn(from_rad=0.0, to_rad=0.0, started_at=0.0, duration_s=0.0)
        self._pitch_turn = Turn(from_rad=0.0, to_rad=0.0, started_at=0.0, duration_s=0.0)

    def is_new_target(self, look_at: LookAt) -> bool:
        """Return whether look_at points elsewhere than where the head is going."""
        new_yaw = look_at.yaw_rad != self._yaw_turn.to_rad
        new_pitch = look_at.pitch_rad != self._pitch_turn.to_rad
        return new_yaw or new_pitch

    def set_target(self, look_at: LookAt, now: float) -> None:
        """Head for look_at, from where the head points at now."""
        self._yaw_turn = Turn(
            from_rad=self._yaw_turn.direction_at(now),
            to_rad=look_at.yaw_rad,
            started_at=now,
            duration_s=look_at.duration_s,
        )
        self._pitch_turn = Turn(
            from_rad=self._pitch_turn.direction_at(now),
            to_rad=look_at.pitch_rad,
            started_at=now,
            duration_s=look_at.duration_s,
        )

    def target_yaw_rad(self) -> float:
        """Return where the head is going, left of the robot's front."""
        return self._yaw_turn.to_rad

    def time_to_target_s(self) -> float:
        """Return how long the head takes to get to its target, from where it set off."""
        return self._yaw_turn.duration_s

    def local_to_world(self, head_pose: np.ndarray, now: float) -> np.ndarray:
        """Return a head pose written straight ahead, pointed where the head points at now.

        It is tilted first, then turned: tilting a head that already faces
        sideways would roll it instead.
        """
        tilted = self._pitch_rotation(self._pitch_turn.direction_at(now)) @ head_pose
        return self._yaw_rotation(self._yaw_turn.direction_at(now)) @ tilted

    def world_to_local(self, head_pose: np.ndarray, now: float) -> np.ndarray:
        """Return a head pose pointed where the head points at now, back straight ahead.

        The reverse of local_to_world: what was added last comes off first.
        """
        facing_front = self._yaw_rotation(-self._yaw_turn.direction_at(now)) @ head_pose
        return self._pitch_rotation(-self._pitch_turn.direction_at(now)) @ facing_front

    @staticmethod
    def _yaw_rotation(yaw_rad: float) -> np.ndarray:
        """Return the 4x4 rotation by yaw_rad around the vertical axis: positive to the left."""
        cos, sin = np.cos(yaw_rad), np.sin(yaw_rad)
        return np.array(
            [
                [cos, -sin, 0.0, 0.0],
                [sin, cos, 0.0, 0.0],
                [0.0, 0.0, 1.0, 0.0],
                [0.0, 0.0, 0.0, 1.0],
            ]
        )

    @staticmethod
    def _pitch_rotation(pitch_rad: float) -> np.ndarray:
        """Return the 4x4 rotation by pitch_rad around the side axis: positive tilts down."""
        cos, sin = np.cos(pitch_rad), np.sin(pitch_rad)
        return np.array(
            [
                [cos, 0.0, sin, 0.0],
                [0.0, 1.0, 0.0, 0.0],
                [-sin, 0.0, cos, 0.0],
                [0.0, 0.0, 0.0, 1.0],
            ]
        )
