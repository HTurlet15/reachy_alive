"""What the robot is told to do on one tick, what was sent to it, and where it really was."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class RobotCommand:
    """What the robot does on one tick: a pose, and the sounds to start.

    An order, carried out once, then dropped. What was sent is kept as a
    CommandedPose.

    Attributes:
        T_world_head: The head's pose in the world frame (frames.py), 4x4.
        antennas_rad: Antenna angles, right then left.
        body_yaw_world_rad: Where the body faces, left of the robot's front;
            None leaves it where it is.
        sounds: Local paths of the sounds to start on this very tick.
        from_move: Whether the pose belongs to a move, its way back to
            neutral included, rather than to breathing.
    """

    T_world_head: np.ndarray
    antennas_rad: np.ndarray
    body_yaw_world_rad: float | None = None
    sounds: tuple[Path, ...] = ()
    from_move: bool = False


@dataclass(frozen=True)
class CommandedPose:
    """A pose sent to the robot: a fact, kept in the state for anyone to read.

    Attributes:
        at: Monotonic clock reading (time.monotonic()) of when it was sent.
        T_world_head: The head's pose in the world frame (frames.py), 4x4.
        antennas_rad: Antenna angles, right then left.
        body_yaw_world_rad: Where the body faces, left of the robot's front;
            None if the command left the body where it was.
    """

    at: float
    T_world_head: np.ndarray
    antennas_rad: np.ndarray
    body_yaw_world_rad: float | None = None


@dataclass(frozen=True)
class MeasuredPose:
    """Where the head really was, measured by the motors: it lags behind the pose sent.

    Attributes:
        at: Monotonic clock reading (time.monotonic()) of when it was measured.
        T_world_head: The head's pose in the world frame (frames.py), 4x4; the
            body's rotation included.
    """

    at: float
    T_world_head: np.ndarray
