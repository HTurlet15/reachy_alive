"""What a decision-maker proposes to the ActionSelector, for one tick."""

from dataclasses import dataclass

from reachy_alive.moves.base import Move


@dataclass(frozen=True)
class LookAt:
    """An order: look there, and take this long to get there.

    An order, like move_to_start: the head follows it, and the
    MotionGenerator keeps where the head points now.

    Attributes:
        yaw_world_rad: Where to look, left of the robot's front, in radians.
        pitch_world_rad: How far below level, in radians; negative looks up,
            like the SDK's head pitch.
        duration_s: How long the head takes to get there; 0 gets it there at
            once.
    """

    yaw_world_rad: float
    pitch_world_rad: float
    duration_s: float


@dataclass(frozen=True)
class Proposal:
    """What a decision-maker wants the robot to do: orders for one tick.

    Every decision-maker returns one, in the same shape: the ActionSelector
    compares them by priority, and hands the one it chooses to the
    MotionGenerator, unchanged. An order, not a fact: it is used once, on the
    tick it is chosen, and never stored in the state.

    Attributes:
        source: Who proposes it: "page", "idle", "face_following", or "try-move" today.
        move_to_start: The move to start now, or None.
        look_at: Where to look from now on, or None to keep looking where
            the robot looks.
    """

    source: str
    move_to_start: Move | None = None
    look_at: LookAt | None = None
