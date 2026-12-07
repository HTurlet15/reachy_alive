"""Chooses, each tick, which proposal the robot follows, if any."""

import logging
import queue

from reachy_alive.control.motion_generator import MotionGenerator
from reachy_alive.decision.idle_manager import IdleManager
from reachy_alive.decision.proposal import Proposal
from reachy_alive.decision.reflexes.gaze_manager import GazeManager
from reachy_alive.decision.reflexes.reflex_manager import ReflexManager

logger = logging.getLogger(__name__)


class ActionSelector:
    """Chooses which proposal the robot follows; the MotionGenerator carries it out.

    A proposal starts a move, says where to look, or both.

    A move plays to its end, then eases back to neutral. Only then is the
    next move chosen: a reflex wins over a move requested from the app's page,
    which wins over where the gaze looks, which wins over an idle move; if
    several requests arrived meanwhile, only the latest plays.
    When there is no move to play, the robot breathes; how long it has been
    breathing, with nobody holding its attention, is what tells IdleManager
    whether an idle move is due. No idle move plays while someone holds the
    gaze's attention.
    """

    def __init__(
        self,
        reflex_manager: ReflexManager,
        gaze_manager: GazeManager,
        idle_manager: IdleManager,
        move_requests: queue.Queue,
        motion_generator: MotionGenerator,
    ) -> None:
        """Keep where proposals come from, and the MotionGenerator it asks.

        Args:
            reflex_manager: Proposes what a reflex reacts with, if any.
            gaze_manager: Proposes where to look when it changes, and tells
                whether someone holds the robot's attention, and since when
                nobody has.
            idle_manager: Proposes an idle move now and then.
            move_requests: The app's page's proposals, in the order clicked.
            motion_generator: Asked whether a move is playing, and how long the robot has
                been breathing. The selector never plays a move itself.
        """
        self._reflex_manager = reflex_manager
        self._gaze_manager = gaze_manager
        self._idle_manager = idle_manager
        self._move_requests = move_requests
        self._motion_generator = motion_generator

    def choose(self, now: float) -> Proposal | None:
        """Return the proposal chosen this tick, highest priority first; None if there is none.

        An order for this tick only: the control loop hands it to the
        MotionGenerator, which keeps what is playing. So the selector asks it
        whether a move is playing, and chooses again only once none is.

        Args:
            now: This tick's time.monotonic() reading.
        """
        # 1. A move, or its way back to neutral, is playing: it goes on to its end.
        if self._motion_generator.is_move_playing(now):
            return None

        # 2. A reflex reacts to what the senses just perceived.
        proposal = self._reflex_manager.propose(now)
        if proposal is not None:
            logger.info("Reacting: %s", proposal)
            return proposal

        # 3. The app's page proposed a move: the latest one.
        proposal = self._latest_page_proposal()
        if proposal is not None:
            logger.info("Playing %s (requested)", proposal.move_to_start.name)
            return proposal

        # 4. The gaze looks somewhere else.
        proposal = self._gaze_manager.propose(now)
        if proposal is not None:
            return proposal

        # 5. Nobody holds the robot's attention, and it has been idle long enough
        # (breathing, and unattended): an idle move, otherwise None to breathe.
        if self._gaze_manager.holds_attention(now):
            return None
        idle_for_s = min(
            self._motion_generator.breathing_for_s(now),
            self._gaze_manager.unattended_for_s(now),
        )
        return self._idle_manager.propose(idle_for_s)

    def _latest_page_proposal(self) -> Proposal | None:
        """Empty the page's queue and return its latest proposal, if any."""
        latest = None
        while True:
            try:
                latest = self._move_requests.get_nowait()
            except queue.Empty:
                return latest
