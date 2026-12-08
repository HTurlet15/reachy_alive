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
        is_move_playing: Whether the last pose RobotController sent belonged
            to a move. Recorded as each pose is sent, so one tick behind the
            MotionGenerator, and waking up and going to sleep count as moves:
            what the senses need to know they may feel the robot itself. The
            ActionSelector asks MotionGenerator.is_move_playing instead.
        last_move_ended_at: When the last move ended (time.monotonic()), or
            None if none did yet.
        last_commanded_pose: The last pose RobotController sent, or None if
            none yet. Its arrays are read-only.
        measured_poses: The poses measured on the last MEASURED_POSES_KEPT
            ticks, oldest first; their arrays are read-only. Read through
            measured_pose_at.
    """

    # How long after a move the robot may still perceive itself: the head
    # still rings, the antennas still settle.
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
        """Return whether the sensors may feel the robot's own motion in a reading.

        True while a move plays, and until SETTLE_AFTER_MOVE_S after it ended.

        Args:
            perceived_at: When the reading was taken, on time.monotonic()'s clock.
        """
        if self.is_move_playing:
            return True
        ended_at = self.last_move_ended_at
        return ended_at is not None and perceived_at - ended_at < self.SETTLE_AFTER_MOVE_S


    def measured_pose_at(self, at: float) -> MeasuredPose | None:
        """Return the pose measured nearest `at`; None if none within MEASURED_POSE_MAX_GAP_S.

        The nearest one, not a blend of the two around `at`: a tick is 20 ms,
        so at most 10 ms of motion apart, less than how well an image's age
        is known (VisionSense.IMAGE_AGE_S).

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
    """What the robot is doing itself, kept so the senses can tell it from the world.

    And where its body was over the last seconds, so a sense can place what
    it read with the head's pose of that moment.

    Written by RobotController only; anyone may read it. Each write builds a
    new RobotSnapshot under the lock; snapshot() hands out the current one,
    which never changes afterwards.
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
        """Record whether RobotController is playing a move, and when the last one ended.

        Waking the robot up counts as a move.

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
        """Record the pose RobotController just sent to the robot.

        Its arrays are copied and made read-only: a reader can never change a
        pose another reader holds.
        """
        frozen_pose = replace(
            pose,
            T_world_head=_read_only_copy(pose.T_world_head),
            antennas_rad=_read_only_copy(pose.antennas_rad),
        )
        with self._lock:
            self._snapshot = replace(self._snapshot, last_commanded_pose=frozen_pose)

    def record_measured_pose(self, pose: MeasuredPose) -> None:
        """Record where the robot's body was measured; past MEASURED_POSES_KEPT, forget the oldest.

        Its array is copied and made read-only, like a commanded pose's.
        """
        frozen_pose = replace(pose, T_world_head=_read_only_copy(pose.T_world_head))
        with self._lock:
            kept = self._snapshot.measured_poses[-(RobotSnapshot.MEASURED_POSES_KEPT - 1) :]
            self._snapshot = replace(self._snapshot, measured_poses=(*kept, frozen_pose))


def _read_only_copy(array: np.ndarray) -> np.ndarray:
    """Return a copy of array that cannot be written to."""
    copy = np.array(array, copy=True)
    copy.setflags(write=False)
    return copy
