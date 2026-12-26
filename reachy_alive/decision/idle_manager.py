"""Idle behavior: an idle move now and then."""

import logging
import random

from reachy_alive.decision.proposal import Proposal
from reachy_alive.moves.base import Move
from reachy_alive.state.state import StateSnapshot

logger = logging.getLogger(__name__)


class IdleManager:
    """Proposes, now and then, an idle move.

    The delay before each one is random, within the range the settings hold.
    It is drawn as soon as it starts running: a new range applies from the
    next idle move on.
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
            idle_for_s: How long the robot has been breathing with no face to
                follow.
        """
        if self._idle_move_after_s is None:
            self._idle_move_after_s = random.uniform(*snapshot.settings.idle_move_interval_range_s)

        if idle_for_s < self._idle_move_after_s:
            return None

        self._idle_move_after_s = None
        move = random.choice(self._idle_moves)
        logger.info("Playing %s", move.name)
        return Proposal(source="idle", move_to_start=move)
