"""Idle behavior: an idle move now and then."""

import logging
import random

from reachy_alive.decision.proposal import Proposal
from reachy_alive.moves.base import Move
from reachy_alive.state.state import StateSnapshot

logger = logging.getLogger(__name__)


class IdleManager:
    """Proposes, now and then, an idle move.

    It never drives the robot: it proposes a move to the ActionSelector,
    which has the MotionGenerator play it, and proposes nothing the rest of the
    time. Idle moves come at random intervals, within the range the settings hold. Each delay is
    drawn as soon as it starts running: a new range applies from the next
    idle move on. It reads no clock: the ActionSelector tells it how long the
    robot has been idle.
    """

    def __init__(self, idle_moves: list[Move]) -> None:
        """Set up the idle move pool.

        Args:
            idle_moves: Moves to pick from when an idle move is due.
        """
        self._idle_moves = idle_moves
        # Drawn on the first tick, then again after each idle move.
        self._idle_move_after_s: float | None = None

    def propose(self, snapshot: StateSnapshot, idle_for_s: float) -> Proposal | None:
        """Propose an idle move if one is due now.

        Reads: snapshot.settings, for the idle move interval.

        Args:
            snapshot: The state at this tick.
            idle_for_s: How long the robot has been idle: breathing since its
                last move ended, and face following inactive.

        Returns:
            A proposal to start a random idle move once that wait has run
            out, otherwise None.
        """
        if self._idle_move_after_s is None:
            self._idle_move_after_s = random.uniform(*snapshot.settings.idle_move_interval_range_s)

        if idle_for_s < self._idle_move_after_s:
            return None

        self._idle_move_after_s = None
        move = random.choice(self._idle_moves)
        logger.info("Playing %s", move.name)
        return Proposal(source="idle", move_to_start=move)
