"""Shared pytest fixtures."""

import queue
from unittest.mock import MagicMock

import numpy as np
import pytest

from reachy_alive.control.motion_generator import MotionGenerator
from reachy_alive.control.robot_controller import RobotController
from reachy_alive.decision.action_selector import ActionSelector
from reachy_alive.decision.proposal import Proposal
from reachy_alive.decision.reflexes.face_following import FaceFollowing
from reachy_alive.decision.reflexes.reflex_manager import ReflexManager
from reachy_alive.moves.base import Move
from reachy_alive.moves.robot_sounds import upload_sounds
from reachy_alive.state.state import State


@pytest.fixture
def fake_reachy_mini():
    """A mock standing in for a connected ReachyMini instance.

    Records calls to goto_target/set_target/play_move without touching
    any real hardware, so move tests can assert on what was
    sent, with no physical robot required.
    """
    robot = MagicMock()
    # SafeShell starts from the measured pose, and set_target returns the pose sent.
    robot.get_current_head_pose.return_value = np.eye(4)
    robot.get_current_joint_positions.return_value = [0.0] * 7, [0.0, 0.0]
    robot.set_target.return_value = None
    return robot


class FakeRecording:
    """Stands in for a Marionette recording: a still head, a turned body.

    Like the SDK's RecordedMove, evaluate() refuses any t at or past the
    last frame.
    """

    HEAD = np.eye(4)
    BODY_YAW_RAD = 0.3

    def __init__(self) -> None:
        self.timestamps = [0.0, 100.0]
        self.evaluated_at: list[float] = []

    @property
    def duration(self) -> float:
        return self.timestamps[-1]

    def evaluate(self, t: float) -> tuple[np.ndarray, np.ndarray, float]:
        if t >= self.timestamps[-1]:
            raise Exception("Tried to evaluate recorded move beyond its duration.")
        self.evaluated_at.append(t)
        return self.HEAD, np.zeros(2), self.BODY_YAW_RAD


@pytest.fixture
def fake_recording():
    """A recording long enough for any move; shorten it with ``timestamps``."""
    return FakeRecording()


@pytest.fixture
def fake_library(fake_recording):
    """A recorded-moves library that returns ``fake_recording`` for any name."""
    library = MagicMock()
    library.get.return_value = fake_recording
    return library


class SoundsAtOnce:
    """A SoundPlayer that starts each sound at once, in the caller's thread.

    Tests can then check play_sound() right after the tick, with no thread
    to wait for. The real SoundPlayer's thread has tests of its own.
    """

    def __init__(self, reachy_mini, uploaded_names) -> None:
        self._reachy_mini = reachy_mini
        self._uploaded_names = uploaded_names

    def start(self) -> None:
        pass

    def play(self, sound) -> None:
        self._reachy_mini.media.play_sound(self._uploaded_names[sound])

    def stop(self) -> None:
        pass


class NoIdleMoves:
    """Stands in for IdleManager: proposes nothing."""

    def propose(self, snapshot, idle_for_s):
        return None


@pytest.fixture
def play(fake_reachy_mini):
    """Play a move on ``fake_reachy_mini`` as the app does, on a simulated clock.

    The ActionSelector chooses it, the MotionGenerator cuts it into ticks and the
    RobotController sends them, every 20 ms, through the move and its way
    back to neutral, without waiting. Returns the commands sent, in order.
    """

    def play_move(move, tick_s=0.02):
        state = State()
        requests = queue.Queue()
        requests.put(Proposal(source="page", move_to_start=move))
        generator = MotionGenerator()
        face_following = FaceFollowing()
        selector = ActionSelector(
            ReflexManager([]), face_following, NoIdleMoves(), requests, generator
        )
        sounds = SoundsAtOnce(fake_reachy_mini, upload_sounds([move], fake_reachy_mini))
        controller = RobotController(selector, generator, sounds)
        commands = []
        now = 0.0
        while True:
            snapshot = state.snapshot()
            command = generator.tick(now, selector.choose(snapshot, now))
            if not command.from_move:
                break
            controller._execute(command, fake_reachy_mini, state.robot, snapshot)
            commands.append(command)
            now += tick_s
        return commands

    return play_move


class StillMove(Move):
    """A move that holds one pose, to test whoever plays moves."""

    HEAD = np.eye(4)
    ANTENNAS = [0.3, -0.3]
    BODY_YAW_RAD = 0.2

    def __init__(self, duration: float = 0.1, sound_cues=()) -> None:
        self.duration = duration
        self.sound_cues = tuple(sound_cues)
        self.draws = 0

    def draw_variations(self) -> None:
        self.draws += 1

    def evaluate(self, t):
        return self.HEAD, self.ANTENNAS, self.BODY_YAW_RAD
