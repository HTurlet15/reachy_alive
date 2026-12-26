"""What a decision-maker proposes to the ActionSelector, for one tick."""

from dataclasses import dataclass

from reachy_alive.moves.base import Move


@dataclass(frozen=True)
class LookAt:
    """An order: look there, and take this long to get there.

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
    """What a decision-maker wants the robot to do: orders for one tick, never stored in the state.

    Attributes:
        source: Who proposes it: "page", "idle", "face_following", or "try-move" today.
        move_to_start: The move to start now, or None.
        look_at: Where to look from now on, or None to keep looking where
            the robot looks.
    """

    source: str
    move_to_start: Move | None = None
    look_at: LookAt | None = None


@dataclass(frozen=True)
class TickResult:
    """What a continuous behaviour says on one tick: its order, if any, and whether it is active.

    "No order" does not mean "not active": an order is sent only when what the
    behaviour wants changes.

    Attributes:
        proposal: A new order, or None.
        is_running: Whether the behaviour is active this tick; while it is,
            no idle move plays.
        idle_for_s: How long since it was last active; 0 while it is,
            infinite before it ever was.
    """

    proposal: Proposal | None
    is_running: bool
    idle_for_s: float
