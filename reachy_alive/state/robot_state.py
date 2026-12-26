"""What the robot is doing itself: whether a move plays, the last pose sent, the poses measured."""

import threading
import time
from dataclasses import dataclass, replace

import numpy as np

from reachy_alive.control.commands import CommandedPose, MeasuredPose


@dataclass(frozen=True)
class RobotSnapshot:
    """What the robot is doing itself, at one moment.

    Attributes:
        is_move_playing: Whether the last pose sent belonged to a move, waking
            up and going to sleep included. For the senses: the ActionSelector
            asks MotionGenerator.is_move_playing, one tick ahead.
        last_move_ended_at: When the last move ended (time.monotonic()), or
            None if none did yet.
        last_commanded_pose: The last pose sent, or None if none yet.
        measured_poses: The last MEASURED_POSES_KEPT poses measured, oldest
            first. Read them through measured_pose_at.
    """

    # After a move, the head still rings and the antennas still settle.
    SETTLE_AFTER_MOVE_S = 0.5
    # 3 s at 50 ticks a second: far more than a sensor is ever late.
    MEASURED_POSES_KEPT = 150
    # Farther than this from every pose measured, an instant is not known.
    MEASURED_POSE_MAX_GAP_S = 0.1

    is_move_playing: bool = False
    last_move_ended_at: float | None = None
    last_commanded_pose: CommandedPose | None = None
    measured_poses: tuple[MeasuredPose, ...] = ()

    def is_moving_itself_at(self, perceived_at: float) -> bool:
        """Return whether the sensors may feel the robot's own move: during it, and just after.

        Args:
            perceived_at: When the reading was taken, on time.monotonic()'s clock.
        """
        if self.is_move_playing:
            return True
        ended_at = self.last_move_ended_at
        return ended_at is not None and perceived_at - ended_at < self.SETTLE_AFTER_MOVE_S


    def measured_pose_at(self, at: float) -> MeasuredPose | None:
        """Return the pose measured nearest `at`; None if none within MEASURED_POSE_MAX_GAP_S.

        No blend of the two around `at`: it is at most 10 ms off, less than how
        well an image's age is known.

        Args:
            at: When a sensor read the world, on time.monotonic()'s clock.
        """
        if not self.measured_poses:
            return None
        nearest = min(self.measured_poses, key=lambda pose: abs(pose.at - at))
        if abs(nearest.at - at) > self.MEASURED_POSE_MAX_GAP_S:
            return None
        return nearest


class RobotState:
    """What the robot is doing itself, so the senses can tell it from the world.

    Written by RobotController only; anyone may read it.
    """

    def __init__(self) -> None:
        """Start with no move playing and no pose sent."""
        self._lock = threading.Lock()
        self._snapshot = RobotSnapshot()

    def snapshot(self) -> RobotSnapshot:
        """Return what the robot is doing itself now, frozen."""
        with self._lock:
            return self._snapshot

    def set_move_playing(self, playing: bool) -> None:
        """Record whether a move plays, waking up included, and when the last one ended.

        Args:
            playing: True when a move starts, False once it has ended.
        """
        with self._lock:
            if playing:
                self._snapshot = replace(self._snapshot, is_move_playing=True)
            else:
                self._snapshot = replace(
                    self._snapshot, is_move_playing=False, last_move_ended_at=time.monotonic()
                )

    def record_commanded_pose(self, pose: CommandedPose) -> None:
        """Record the pose just sent, its arrays copied and made read-only."""
        frozen_pose = replace(
            pose,
            T_world_head=_read_only_copy(pose.T_world_head),
            antennas_rad=_read_only_copy(pose.antennas_rad),
        )
        with self._lock:
            self._snapshot = replace(self._snapshot, last_commanded_pose=frozen_pose)

    def record_measured_pose(self, pose: MeasuredPose) -> None:
        """Record the pose just measured, copied and read-only; forget the oldest one kept."""
        frozen_pose = replace(pose, T_world_head=_read_only_copy(pose.T_world_head))
        with self._lock:
            kept = self._snapshot.measured_poses[-(RobotSnapshot.MEASURED_POSES_KEPT - 1) :]
            self._snapshot = replace(self._snapshot, measured_poses=(*kept, frozen_pose))


def _read_only_copy(array: np.ndarray) -> np.ndarray:
    """Return a copy of array that cannot be written to."""
    copy = np.array(array, copy=True)
    copy.setflags(write=False)
    return copy
