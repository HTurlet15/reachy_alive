"""Chooses, each tick, which proposal the robot follows, if any."""

import logging
import queue

from reachy_alive.control.motion_generator import MotionGenerator
from reachy_alive.decision.idle_manager import IdleManager
from reachy_alive.decision.proposal import Proposal
from reachy_alive.decision.reflexes.face_following import FaceFollowing
from reachy_alive.decision.reflexes.reflex_manager import ReflexManager
from reachy_alive.state.state import StateSnapshot

logger = logging.getLogger(__name__)


class ActionSelector:
    """Chooses which proposal the robot follows; the MotionGenerator carries it out.

    Highest priority first:
    1. The move playing, until it is back to neutral: nobody is asked meanwhile.
    2. A brief reflex.
    3. A move requested from the app's page: the latest one.
    4. Following a face. Its attention can run out during a move: it then
       lets go on the first tick after it.
    5. An idle move, once the robot has been breathing for a while with no
       face to follow.
    """

    def __init__(
        self,
        reflex_manager: ReflexManager,
        face_following: FaceFollowing,
        idle_manager: IdleManager,
        move_requests: queue.Queue,
        motion_generator: MotionGenerator,
    ) -> None:
        """Keep where proposals come from, and the MotionGenerator it asks.

        Args:
            reflex_manager: Proposes what a reflex reacts with, if any.
            face_following: Proposes where to look, when it changes.
            idle_manager: Proposes an idle move now and then.
            move_requests: The app's page's proposals, in the order clicked.
            motion_generator: Only asked whether a move plays, and for how
                long the robot has been breathing.
        """
        self._reflex_manager = reflex_manager
        self._face_following = face_following
        self._idle_manager = idle_manager
        self._move_requests = move_requests
        self._motion_generator = motion_generator

    def choose(self, snapshot: StateSnapshot, now: float) -> Proposal | None:
        """Return the proposal chosen for this tick only, or None if there is none.

        Args:
            snapshot: The state at this tick, handed to every decision-maker.
            now: This tick's time.monotonic() reading.
        """
        # 1. A move, or its way back to neutral, is playing: it goes on to its end.
        if self._motion_generator.is_move_playing(now):
            return None

        # 2. A reflex reacts to what the senses just perceived.
        proposal = self._reflex_manager.propose(snapshot, now)
        if proposal is not None:
            logger.info("Reacting: %s", proposal)
            return proposal

        # 3. The app's page proposed a move: the latest one.
        proposal = self._latest_page_proposal()
        if proposal is not None:
            logger.info("Playing %s (requested)", proposal.move_to_start.name)
            return proposal

        # 4. Following a face: the head looks somewhere else.
        face_following = self._face_following.tick(snapshot, now)
        if face_following.proposal is not None:
            return face_following.proposal

        # 5. No face to follow: an idle move if one is due, otherwise None to breathe.
        if face_following.is_running:
            return None
        idle_for_s = min(self._motion_generator.breathing_for_s(now), face_following.idle_for_s)
        return self._idle_manager.propose(snapshot, idle_for_s)

    def _latest_page_proposal(self) -> Proposal | None:
        """Empty the page's queue and return its latest proposal, if any."""
        latest = None
        while True:
            try:
                latest = self._move_requests.get_nowait()
            except queue.Empty:
                return latest
