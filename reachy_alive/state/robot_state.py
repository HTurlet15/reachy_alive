"""What the robot is doing itself: whether a move plays, and the last pose sent."""

import threading
import time

from reachy_alive.control.commands import CommandedPose


class RobotState:
    """What the robot is doing itself, kept so the senses can tell it from the world.

    Written by RobotController only; anyone may read it. Every read and write
    holds one private lock, so a reader never sees half an update.
    """

    # How long after a move the robot may still perceive itself: the head
    # still rings, the antennas still settle.
    SETTLE_AFTER_MOVE_S = 0.5

    def __init__(self) -> None:
        """Start with no move playing and no pose sent."""
        self._lock = threading.Lock()
        self._move_playing = False
        self._last_move_ended_at: float | None = None
        self._commanded_pose: CommandedPose | None = None

    def set_move_playing(self, playing: bool) -> None:
        """Record whether RobotController is playing a move, and when the last one ended.

        Waking the robot up counts as a move.

        Args:
            playing: True when a move starts, False once it has ended.
        """
        with self._lock:
            self._move_playing = playing
            if not playing:
                self._last_move_ended_at = time.monotonic()

    def is_move_playing(self) -> bool:
        """Return whether the last pose RobotController sent belonged to a move.

        Recorded as each pose is sent, so one tick behind the MotionGenerator,
        and waking up and going to sleep count as moves: what the senses need
        to know they may feel the robot itself. The ActionSelector asks
        MotionGenerator.is_move_playing instead.
        """
        with self._lock:
            return self._move_playing

    def last_move_ended_at(self) -> float | None:
        """Return when the last move ended (time.monotonic()), or None if none did yet."""
        with self._lock:
            return self._last_move_ended_at

    def is_moving_itself_at(self, perceived_at: float) -> bool:
        """Return whether the sensors may feel the robot's own motion in a reading.

        True while a move plays, and until SETTLE_AFTER_MOVE_S after it ended.

        Args:
            perceived_at: When the reading was taken, on time.monotonic()'s clock.
        """
        with self._lock:
            if self._move_playing:
                return True
            ended_at = self._last_move_ended_at
        return ended_at is not None and perceived_at - ended_at < self.SETTLE_AFTER_MOVE_S

    def record_commanded_pose(self, pose: CommandedPose) -> None:
        """Record the pose RobotController just sent to the robot."""
        with self._lock:
            self._commanded_pose = pose

    def last_commanded_pose(self) -> CommandedPose | None:
        """Return the last pose RobotController sent, or None if none yet."""
        with self._lock:
            return self._commanded_pose
