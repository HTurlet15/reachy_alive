"""Unit tests for ActionSelector, with still moves on a simulated clock."""

import math
import queue
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

from reachy_alive.control.motion_generator import MotionGenerator
from reachy_alive.control.robot_controller import RobotController
from reachy_alive.decision.action_selector import ActionSelector
from reachy_alive.decision.idle_manager import IdleManager
from reachy_alive.decision.proposal import LookAt, Proposal, TickResult
from reachy_alive.decision.reflexes.face_following_reflex import (
    FaceAttention,
    FaceFollowingReflex,
)
from reachy_alive.decision.reflexes.reflex_manager import ReflexManager
from reachy_alive.moves.base import NEUTRAL_ANTENNAS_RAD, SoundCue
from reachy_alive.state.state import State
from reachy_alive.state.vision_facts import FaceTrack
from tests.conftest import SoundsAtOnce, StillMove

SNEEZE = Path("/local/sneeze.wav")


class FakeFaceFollowing:
    """A FaceFollowingReflex proposing ``proposal`` on every tick, maybe running."""

    def __init__(self, proposal=None, is_running=False, idle_for_s=math.inf) -> None:
        self.proposal = proposal
        self.is_running = is_running
        self.idle_for_s = idle_for_s

    def tick(self, snapshot, now):
        return TickResult(self.proposal, self.is_running, self.idle_for_s)


def idle_proposing(move):
    """An IdleManager that proposes ``move`` (None: nothing) on every tick."""
    idle_manager = MagicMock()
    idle_manager.propose.return_value = (
        Proposal(source="idle", move_to_start=move) if move is not None else None
    )
    return idle_manager


class Loop:
    """Runs a selector tick by tick, sending each command to a fake robot."""

    def __init__(
        self,
        idle_manager,
        fake_reachy_mini,
        requests=None,
        state=None,
        reflexes=None,
        face_following=None,
    ) -> None:
        self.state = state or State()
        self.requests = requests or queue.Queue()
        self.generator = MotionGenerator()
        self.selector = ActionSelector(
            ReflexManager(reflexes or []),
            face_following or FakeFaceFollowing(),
            idle_manager,
            self.requests,
            self.generator,
        )
        sounds = SoundsAtOnce(fake_reachy_mini, {SNEEZE: "/robot/sneeze.wav"})
        self.controller = RobotController(self.selector, self.generator, sounds)
        self.fake_reachy_mini = fake_reachy_mini

    def choose(self, now):
        """Ask the selector once, with a snapshot taken now, as the RobotController does."""
        return self.selector.choose(self.state.snapshot(), now)

    def tick(self, now):
        snapshot = self.state.snapshot()
        proposal = self.selector.choose(snapshot, now)
        command = self.generator.tick(now, proposal)
        self.controller._execute(command, self.fake_reachy_mini, self.state.robot, snapshot)
        return command

    def ticks(self, start_s, end_s, step_s=0.02):
        """Run every tick from start_s up to end_s, and return their commands."""
        return [self.tick(now) for now in np.arange(start_s, end_s, step_s)]


def test_plays_the_idle_move_idle_proposes(fake_reachy_mini):
    loop = Loop(idle_proposing(StillMove()), fake_reachy_mini)

    command = loop.tick(1.0)

    assert command.from_move
    assert command.body_yaw_world_rad == StillMove.BODY_YAW_RAD


def test_breathes_when_nobody_proposes_a_move(fake_reachy_mini):
    loop = Loop(idle_proposing(None), fake_reachy_mini)

    assert not loop.tick(1.0).from_move


def test_a_requested_move_wins_over_idle(fake_reachy_mini):
    idle_manager = idle_proposing(StillMove())
    requested = StillMove()
    requested.BODY_YAW_RAD = -0.4
    loop = Loop(idle_manager, fake_reachy_mini)
    loop.requests.put(Proposal(source="page", move_to_start=requested))

    assert loop.tick(1.0).body_yaw_world_rad == -0.4
    idle_manager.propose.assert_not_called()


def test_only_the_latest_request_plays(fake_reachy_mini):
    first, latest = StillMove(), StillMove()
    loop = Loop(idle_proposing(None), fake_reachy_mini)
    loop.requests.put(Proposal(source="page", move_to_start=first))
    loop.requests.put(Proposal(source="page", move_to_start=latest))

    loop.tick(1.0)

    assert (first.draws, latest.draws) == (0, 1)
    assert loop.requests.empty()


def test_a_sound_goes_out_once_on_the_first_tick_at_its_cue(fake_reachy_mini):
    move = StillMove(duration=0.2, sound_cues=[SoundCue(at_s=0.05, path=SNEEZE)])
    loop = Loop(idle_proposing(move), fake_reachy_mini)

    commands = loop.ticks(1.0, 1.2)  # ticks 0, 20, 40, 60 ms… into the move

    assert [command.sounds for command in commands[:4]] == [(), (), (), (SNEEZE,)]
    fake_reachy_mini.media.play_sound.assert_called_once_with("/robot/sneeze.wav")


def test_the_way_back_starts_where_the_move_ended_and_ends_at_neutral(fake_reachy_mini):
    idle_manager = idle_proposing(StillMove(duration=0.1))
    loop = Loop(idle_manager, fake_reachy_mini)
    loop.tick(1.0)  # the move starts
    idle_manager.propose.return_value = None

    commands = loop.ticks(1.02, 1.8)
    from_move = [command for command in commands if command.from_move]

    way_back = from_move[4:]  # the move's ticks at 20 to 80 ms, then the way back
    np.testing.assert_allclose(way_back[0].antennas_rad, StillMove.ANTENNAS)
    np.testing.assert_allclose(way_back[-1].antennas_rad, NEUTRAL_ANTENNAS_RAD, atol=1e-3)


def test_nobody_is_heard_while_a_move_and_its_way_back_play(fake_reachy_mini):
    idle_manager = idle_proposing(StillMove(duration=0.1))
    loop = Loop(idle_manager, fake_reachy_mini)
    loop.tick(1.0)  # the idle move starts
    requested = StillMove()
    loop.requests.put(Proposal(source="page", move_to_start=requested))

    commands = loop.ticks(1.02, 1.57)  # the rest of the move, then most of its way back

    assert all(command.from_move for command in commands)
    assert idle_manager.propose.call_count == 1
    assert requested.draws == 0
    loop.tick(1.62)  # the way back is over: the request plays on this very tick
    assert requested.draws == 1


def assert_neutral(command):
    """Check that a breathing command is the neutral pose, where breathing starts."""
    assert not command.from_move
    np.testing.assert_allclose(command.T_world_head, np.eye(4), atol=1e-9)
    np.testing.assert_allclose(command.antennas_rad, NEUTRAL_ANTENNAS_RAD)


def test_breathing_starts_from_neutral(fake_reachy_mini):
    assert_neutral(Loop(idle_proposing(None), fake_reachy_mini).tick(7.3))


def test_breathing_keeps_its_own_rhythm_between_moves(fake_reachy_mini):
    loop = Loop(idle_proposing(None), fake_reachy_mini)
    loop.tick(5.0)

    command = loop.tick(6.0)  # 1 s into the breath

    assert not np.allclose(command.antennas_rad, NEUTRAL_ANTENNAS_RAD)


def test_breathing_restarts_from_neutral_after_a_move(fake_reachy_mini):
    idle_manager = idle_proposing(None)
    loop = Loop(idle_manager, fake_reachy_mini)
    loop.ticks(5.0, 6.0)  # a second of breathing
    idle_manager.propose.return_value = Proposal(source="idle", move_to_start=StillMove(0.1))
    loop.tick(6.0)  # an idle move starts
    idle_manager.propose.return_value = None

    commands = loop.ticks(6.02, 7.0)

    assert_neutral(next(command for command in commands if not command.from_move))


def test_the_end_of_a_move_restarts_the_idle_timer(fake_reachy_mini):
    idle_manager = idle_proposing(StillMove(duration=0.1))
    loop = Loop(idle_manager, fake_reachy_mini)
    loop.tick(1.0)
    idle_manager.propose.return_value = None

    loop.ticks(1.02, 2.0)

    assert loop.state.robot.snapshot().last_move_ended_at is not None
    assert not loop.state.robot.snapshot().is_move_playing


# time.monotonic() starts anywhere: the robot's timing must not depend on it.
@pytest.mark.parametrize("clock_at_start", [0.0, 18342.7])
def test_the_robot_rests_for_the_whole_delay_between_two_idle_moves(
    fake_reachy_mini, clock_at_start
):
    # The real IdleManager: with a mock, the idle moves once ran back to back.
    state = State()
    state.settings.set_idle_move_interval_range_s(5.0, 5.0)
    idle_manager = IdleManager([StillMove(duration=2.0)])
    loop = Loop(idle_manager, fake_reachy_mini, state=state)

    times = np.round(clock_at_start + np.arange(0.0, 20.0, 0.02), 2)
    commands = [loop.tick(now) for now in times]
    starts = [
        float(now - clock_at_start)
        for now, before, after in zip(times[1:], commands[:-1], commands[1:], strict=True)
        if after.from_move and not before.from_move
    ]

    # 2 s of move, 0.5 s of way back, then 5 s of rest again.
    assert starts == pytest.approx([5.0, 12.5])


class AlwaysLooking:
    """A reflex that proposes looking left on every tick."""

    PROPOSAL = Proposal(
        source="reflex", look_at=LookAt(yaw_world_rad=0.5, pitch_world_rad=0.0, duration_s=1.0)
    )

    def propose(self, snapshot, now):
        return self.PROPOSAL


def test_a_reflex_wins_over_a_move_requested_from_the_page(fake_reachy_mini):
    loop = Loop(idle_proposing(None), fake_reachy_mini, reflexes=[AlwaysLooking()])
    loop.requests.put(Proposal(source="page", move_to_start=StillMove()))

    assert loop.choose(now=1.0) is AlwaysLooking.PROPOSAL


# The face_following

LOOK_LEFT = Proposal(
    source="face_following", look_at=LookAt(yaw_world_rad=0.5, pitch_world_rad=0.0, duration_s=1.0)
)


def test_face_following_wins_over_an_idle_move(fake_reachy_mini):
    idle_manager = idle_proposing(StillMove())
    loop = Loop(idle_manager, fake_reachy_mini, face_following=FakeFaceFollowing(LOOK_LEFT))

    assert loop.choose(now=1.0) is LOOK_LEFT
    idle_manager.propose.assert_not_called()


def test_a_move_requested_from_the_page_wins_over_face_following(fake_reachy_mini):
    requested = Proposal(source="page", move_to_start=StillMove())
    loop = Loop(idle_proposing(None), fake_reachy_mini, face_following=FakeFaceFollowing(LOOK_LEFT))
    loop.requests.put(requested)

    assert loop.choose(now=1.0) is requested


def test_no_idle_move_while_face_following_is_running(fake_reachy_mini):
    idle_manager = idle_proposing(StillMove())
    loop = Loop(idle_manager, fake_reachy_mini, face_following=FakeFaceFollowing(is_running=True))

    assert loop.choose(now=1.0) is None
    idle_manager.propose.assert_not_called()


def test_the_idle_move_comes_once_face_following_stops(fake_reachy_mini):
    face_following = FakeFaceFollowing(is_running=True)
    loop = Loop(idle_proposing(StillMove()), fake_reachy_mini, face_following=face_following)
    loop.choose(now=1.0)

    face_following.is_running = False

    assert loop.choose(now=1.02).source == "idle"


def test_the_idle_move_waits_its_delay_after_attention_too(fake_reachy_mini):
    # Breathing for long, but someone held its attention until 2 s ago.
    state = State()
    state.settings.set_idle_move_interval_range_s(5.0, 5.0)
    face_following = FakeFaceFollowing(idle_for_s=2.0)
    idle_manager = IdleManager([StillMove()])
    loop = Loop(idle_manager, fake_reachy_mini, state=state, face_following=face_following)
    loop.ticks(0.0, 10.0)  # 10 s of breathing, no idle move: only 2 s off any face

    face_following.idle_for_s = 5.0

    assert loop.choose(now=10.0).source == "idle"


def test_no_idle_move_right_after_face_following_lets_go(fake_reachy_mini):
    # Seen on the robot: an idle move started 20 ms after each let-go, head still turning.
    state = State()
    state.settings.set_idle_move_interval_range_s(5.0, 5.0)
    face = FaceTrack(
        perceived_at=20.0, position_world_m=(1.0, 0.3, 0.0), velocity_world_m_s=(0.0, 0.0, 0.0)
    )
    face_following = FaceFollowingReflex()
    idle_manager = IdleManager([StillMove()])
    loop = Loop(idle_manager, fake_reachy_mini, state=state, face_following=face_following)
    loop.ticks(0.0, 20.0)  # 20 s of breathing: an idle move plays at 5 s, then the robot rests
    state.vision.record_face_appeared(20.0, face)
    let_go_at = 20.0 + FaceAttention.FACE_INTEREST_MAX_S

    commands = loop.ticks(20.0, let_go_at + 6.0)
    first_move_after = next(
        round(20.0 + i * 0.02, 2)
        for i, (before, after) in enumerate(zip(commands, commands[1:], strict=False), start=1)
        if after.from_move and not before.from_move
    )

    assert first_move_after == pytest.approx(let_go_at + 5.0, abs=0.05)  # within a tick or two
