"""Commands the MotionGenerator hands to RobotController, one per tick.

Decision-makers propose; the ActionSelector chooses; the MotionGenerator turns
the chosen move into a command each tick; RobotController executes it, and
is the only one to drive the robot.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class RobotCommand:
    """What the robot does on one tick: a pose, and the sounds to start.

    An order: the MotionGenerator builds one per tick, and the RobotController
    carries it out once, right away, then drops it. A sound is put in the
    command only on the tick it is due, so the controller starts every sound
    it receives at once. What was sent is kept as a CommandedPose.

    Attributes:
        T_world_head: The head's pose in the world frame (frames.py), 4x4.
        antennas_rad: Antenna angles, right then left.
        body_yaw_world_rad: Where the body faces, left of the robot's front.
            The MotionGenerator always sets it; None would leave the body
            where it is.
        sounds: Local paths of the sounds to start this tick.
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
    """A pose RobotController sent to the robot.

    A fact, kept for anyone to read at any time: the antenna push detector
    compares it with where the antennas really are, and face following
    reads from it where the body faces. Unlike the RobotCommand it comes
    from, it says when it was sent, and holds no sound.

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
    """Where the robot's body really was, measured by its motors: the mirror of CommandedPose.

    What the robot measures of itself (its posture, felt by the motors'
    position sensors), not what the senses measure of the world. The head
    lags behind the pose sent: this is where it was. RobotController records
    one on every tick; RobotState keeps the last ones, so a detector can ask
    where the head was when its sensor read the world.

    Attributes:
        at: Monotonic clock reading (time.monotonic()) of when it was measured.
        T_world_head: The head's pose in the world frame (frames.py), 4x4; the
            body's rotation included.
    """

    at: float
    T_world_head: np.ndarray
