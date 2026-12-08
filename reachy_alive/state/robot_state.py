"""What the robot is doing itself: whether a move plays, and the last pose sent."""

import threading
import time
from dataclasses import dataclass, replace

import numpy as np

from reachy_alive.control.commands import CommandedPose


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
    """

    # How long after a move the robot may still perceive itself: the head
    # still rings, the antennas still settle.
    SETTLE_AFTER_MOVE_S = 0.5

    is_move_playing: bool = False
    last_move_ended_at: float | None = None
    last_commanded_pose: CommandedPose | None = None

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


class RobotState:
    """What the robot is doing itself, kept so the senses can tell it from the world.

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

    def is_move_playing(self) -> bool:
        """Return whether the last pose sent belonged to a move (see RobotSnapshot)."""
        return self.snapshot().is_move_playing

    def last_move_ended_at(self) -> float | None:
        """Return when the last move ended (see RobotSnapshot)."""
        return self.snapshot().last_move_ended_at

    def is_moving_itself_at(self, perceived_at: float) -> bool:
        """Return whether the sensors may feel the robot's own motion (see RobotSnapshot)."""
        return self.snapshot().is_moving_itself_at(perceived_at)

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

    def last_commanded_pose(self) -> CommandedPose | None:
        """Return the last pose RobotController sent (see RobotSnapshot)."""
        return self.snapshot().last_commanded_pose


def _read_only_copy(array: np.ndarray) -> np.ndarray:
    """Return a copy of array that cannot be written to."""
    copy = np.array(array, copy=True)
    copy.setflags(write=False)
    return copy
