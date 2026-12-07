"""What the robot is doing itself: whether a move plays, and the last pose sent."""

import threading
import time

from reachy_alive.control.commands import CommandedPose


class RobotState:
    """What the robot is doing itself, kept so the senses can tell it from the world.

    Written by RobotController only; anyone may read it. Every read and write
    holds one private lock, so a reader never sees half an update.
    """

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
        """Return whether RobotController is playing a move right now."""
        with self._lock:
            return self._move_playing

    def last_move_ended_at(self) -> float | None:
        """Return when the last move ended (time.monotonic()), or None if none did yet."""
        with self._lock:
            return self._last_move_ended_at

    def record_commanded_pose(self, pose: CommandedPose) -> None:
        """Record the pose RobotController just sent to the robot."""
        with self._lock:
            self._commanded_pose = pose

    def last_commanded_pose(self) -> CommandedPose | None:
        """Return the last pose RobotController sent, or None if none yet."""
        with self._lock:
            return self._commanded_pose
