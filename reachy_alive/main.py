"""Reachy Alive: the app that makes a Reachy Mini feel alive, and its entry point."""

import logging
import queue
import threading

from reachy_mini import ReachyMini, ReachyMiniApp
from reachy_mini.motion.recorded_move import RecordedMoves

from reachy_alive.control.motion_generator import MotionGenerator
from reachy_alive.control.robot_controller import RobotController
from reachy_alive.control.sound_player import SoundPlayer
from reachy_alive.decision.action_selector import ActionSelector
from reachy_alive.decision.idle_manager import IdleManager
from reachy_alive.decision.proposal import Proposal
from reachy_alive.decision.reflexes.face_following_reflex import FaceFollowingReflex
from reachy_alive.decision.reflexes.reflex_manager import ReflexManager
from reachy_alive.moves.base import LibraryMove, Move
from reachy_alive.moves.robot_sounds import upload_sounds
from reachy_alive.moves.sneezing import Sneezing
from reachy_alive.moves.stretching import Stretching
from reachy_alive.moves.yawning import Yawning
from reachy_alive.perception.sense_manager import SenseManager
from reachy_alive.recorder import recorder_from_environment
from reachy_alive.routes import create_router
from reachy_alive.state.state import State


class ReachyAlive(ReachyMiniApp):
    """The app as the SDK runs it: it builds every part, wires them, and runs the loop."""

    custom_app_url: str | None = "http://0.0.0.0:8042"
    request_media_backend: str | None = None

    def run(self, reachy_mini: ReachyMini, stop_event: threading.Event):
        """Build every part of the app, wire them together, and run the loop.

        Called by the SDK once the robot is connected. Blocks until
        stop_event is set.

        Args:
            reachy_mini: Connected robot instance.
            stop_event: Set by the SDK to stop the app.
        """
        # What the robot knows, shared across threads: what it senses, what it
        # does, the page's settings. Each part goes only where it is read or written.
        state = State()

        # The moves idle picks from. The page can play the same moves, looked
        # up by name, so two moves must never share one.
        idle_moves = self._build_idle_moves()
        idle_moves_by_name = {move.name: move for move in idle_moves}
        if len(idle_moves_by_name) != len(idle_moves):
            raise ValueError("Two moves share the same name")

        # Every sound is made playable now, once: no move uploads anything
        # while it plays, whether idle picks it or the page asks for it.
        uploaded_names = upload_sounds(idle_moves, reachy_mini)

        # The senses, each in its own thread: they read the robot and write
        # facts to state, never driving it. Built before the routes,
        # which need their names; started after.
        # Records what the robot perceives and does, if REACHY_ALIVE_RECORD
        # names a recording: scripts/replay.py replays it without the robot.
        recorder = recorder_from_environment()
        recorder.start()
        sense_manager = SenseManager(reachy_mini, state, recorder)

        # The page's routes run in the web server's thread: they only drop
        # their proposals in this queue and read the facts or change the settings,
        # never touching the robot.
        move_requests: queue.Queue[Proposal] = queue.Queue()
        self.settings_app.include_router(
            create_router(
                idle_moves_by_name,
                move_requests,
                state,
                sense_manager.available_sense_names(),
            )
        )

        sense_manager.start(stop_event)

        # Most urgent first. None yet: the first comes with the antenna grumble.
        reflex_manager = ReflexManager([])
        face_following = FaceFollowingReflex()
        idle_manager = IdleManager(idle_moves)
        motion_generator = MotionGenerator()
        action_selector = ActionSelector(
            reflex_manager, face_following, idle_manager, move_requests, motion_generator
        )
        robot_controller = RobotController(
            action_selector, motion_generator, SoundPlayer(reachy_mini, uploaded_names), recorder
        )

        # The control loop, in this thread, until the app stops. The senses
        # stop first: the robot closes once run() returns.
        try:
            robot_controller.run(reachy_mini, state, stop_event)
        finally:
            stop_event.set()
            sense_manager.join()
            recorder.stop()

    def _build_idle_moves(self) -> list[Move]:
        """Build the moves the idle manager picks from."""
        # Both datasets are public: no token, or a robot with an expired
        # Hugging Face login would get a 401 on the first download.
        pollen_emotions = RecordedMoves("pollen-robotics/reachy-mini-emotions-library", token=False)
        reachy_alive_recordings = RecordedMoves("HTurlet15/reachy-alive", token=False)

        # Recorded by Pollen, played as-is. Excludes waiting, mini-deep-sleep
        # and toc-toc-toc, which wedge the IK solver (pollen-robotics/reachy_mini#1417).
        pollen_moves = self._library_moves(pollen_emotions, [
            "boredom1", "tired1", "serenity1", "curious1", "lonely1",
        ])

        # Recorded by hand in Marionette, played as-is.
        marionette_moves = self._library_moves(reachy_alive_recordings, [
            "hiccup-full",
        ])

        # Written entirely in code.
        coded_moves = [Stretching(), Yawning()]

        # Recorded head, coded antennas.
        mixed_moves = [Sneezing(reachy_alive_recordings)]

        return pollen_moves + marionette_moves + coded_moves + mixed_moves

    def _library_moves(self, library: RecordedMoves, names: list[str]) -> list[Move]:
        """Wrap named moves from a library, checking they all exist."""
        available = library.list_moves()
        missing = [name for name in names if name not in available]
        if missing:
            raise ValueError(f"Moves not found in library: {missing}")
        return [LibraryMove(name, library) for name in names]


if __name__ == "__main__":
    # Run directly, this script is the program, and nothing else sets up
    # logging: show this app's info logs, and warnings from everything else.
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("reachy_alive").setLevel(logging.INFO)

    app = ReachyAlive()
    try:
        app.wrapped_run()
    except KeyboardInterrupt:
        app.stop()
