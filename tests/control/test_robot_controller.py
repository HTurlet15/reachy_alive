"""Unit tests for RobotController."""

import logging
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest
from websockets.exceptions import ConnectionClosedError
from websockets.frames import Close

from reachy_alive.control.commands import RobotCommand
from reachy_alive.control.robot_controller import RobotController
from reachy_alive.state.robot_state import RobotState
from reachy_alive.state.state import State


def _state_with(robot):
    """A State whose robot part is robot, so the test can read what the controller wrote."""
    state = State()
    if robot is not None:
        state.robot = robot
    return state


def execute(controller, command, reachy_mini, robot) -> None:
    """Execute command as the loop does, with a snapshot of robot taken at this tick."""
    controller._execute(command, reachy_mini, robot, _state_with(robot).snapshot())


def run_one_tick(command, reachy_mini, robot=None) -> None:
    """Run RobotController's loop for exactly one tick, executing ``command``."""
    stop_event = threading.Event()

    def tick(*args, **kwargs):
        stop_event.set()  # the loop exits after this tick
        return command

    motion_generator = MagicMock()
    motion_generator.tick.side_effect = tick

    RobotController(MagicMock(), motion_generator, MagicMock()).run(
        reachy_mini, _state_with(robot), stop_event
    )

def test_robot_command_sends_the_pose_to_the_robot(fake_reachy_mini):
    head = np.eye(4)
    antennas = np.array([-0.17, 0.17])

    run_one_tick(RobotCommand(T_world_head=head, antennas_rad=antennas), fake_reachy_mini)

    fake_reachy_mini.set_target.assert_called_once()
    sent = fake_reachy_mini.set_target.call_args.kwargs
    np.testing.assert_allclose(sent["head"], head, atol=1e-6)  # SafeShell sends its own array
    assert sent["antennas"] is antennas


def test_a_failing_tick_still_puts_the_robot_to_sleep(fake_reachy_mini):
    motion_generator = MagicMock()
    motion_generator.tick.side_effect = RuntimeError("a move failed")

    with pytest.raises(RuntimeError):
        RobotController(MagicMock(), motion_generator, MagicMock()).run(
            fake_reachy_mini, State(), threading.Event()
        )

    fake_reachy_mini.goto_sleep.assert_called_once()
    fake_reachy_mini.disable_motors.assert_called_once()


def test_a_lost_connection_stays_the_error_that_stops_the_app(fake_reachy_mini, caplog):
    lost = ConnectionError("Lost connection with the server.")
    fake_reachy_mini.set_target.side_effect = lost
    fake_reachy_mini.goto_sleep.side_effect = ConnectionError("Lost connection with the server.")
    motion_generator = MagicMock()
    motion_generator.tick.return_value = RobotCommand(
        T_world_head=np.eye(4), antennas_rad=np.zeros(2)
    )

    with caplog.at_level(logging.WARNING, logger="reachy_alive"):
        with pytest.raises(ConnectionError) as raised:
            RobotController(MagicMock(), motion_generator, MagicMock()).run(
                fake_reachy_mini, State(), threading.Event()
            )

    assert raised.value is lost  # the tick's error, not the shutdown's
    assert "Could not put the robot to sleep" in caplog.text
    fake_reachy_mini.disable_motors.assert_not_called()


def test_a_websocket_closed_at_shutdown_is_a_lost_connection_too(fake_reachy_mini, caplog):
    # In the first second, before the SDK notices, writing to the closed
    # WebSocket raises from websockets, "from None": that hid the loop's error.
    restart = Close(1012, "service restart")
    lost = ConnectionClosedError(restart, restart, True)
    fake_reachy_mini.set_target.side_effect = lost
    fake_reachy_mini.goto_sleep.side_effect = ConnectionClosedError(restart, restart, True)
    motion_generator = MagicMock()
    motion_generator.tick.return_value = RobotCommand(
        T_world_head=np.eye(4), antennas_rad=np.zeros(2)
    )

    with caplog.at_level(logging.WARNING, logger="reachy_alive"):
        with pytest.raises(ConnectionClosedError) as raised:
            RobotController(MagicMock(), motion_generator, MagicMock()).run(
                fake_reachy_mini, State(), threading.Event()
            )

    assert raised.value is lost
    assert "Could not put the robot to sleep" in caplog.text


def test_any_other_error_at_shutdown_still_shows(fake_reachy_mini):
    fake_reachy_mini.goto_sleep.side_effect = RuntimeError("a bug in going to sleep")
    stop_event = threading.Event()
    stop_event.set()

    with pytest.raises(RuntimeError, match="a bug in going to sleep"):
        controller = RobotController(MagicMock(), MagicMock(), MagicMock())
        controller.run(fake_reachy_mini, State(), stop_event)


def test_waking_up_counts_as_a_move_playing(fake_reachy_mini):
    robot = RobotState()
    playing_during_wake_up = []
    playing_once_awake = []
    fake_reachy_mini.wake_up.side_effect = lambda: playing_during_wake_up.append(
        robot.snapshot().is_move_playing
    )
    fake_reachy_mini.set_target.side_effect = lambda **_: playing_once_awake.append(
        robot.snapshot().is_move_playing
    )

    run_one_tick(
        RobotCommand(T_world_head=np.eye(4), antennas_rad=np.zeros(2)), fake_reachy_mini, robot
    )

    assert playing_during_wake_up == [True]
    assert playing_once_awake == [False]  # back to poses, before going to sleep


def test_robot_command_records_the_pose_it_sends(fake_reachy_mini):
    robot = RobotState()
    head = np.eye(4)
    antennas = np.array([-0.17, 0.17])
    before = time.monotonic()

    run_one_tick(RobotCommand(T_world_head=head, antennas_rad=antennas), fake_reachy_mini, robot)

    pose = robot.snapshot().last_commanded_pose
    assert np.array_equal(pose.T_world_head, head)
    assert np.array_equal(pose.antennas_rad, antennas)
    assert pose.at >= before


def test_going_to_sleep_counts_as_a_move_playing(fake_reachy_mini):
    robot = RobotState()
    playing_while_going_to_sleep = []
    fake_reachy_mini.goto_sleep.side_effect = lambda: playing_while_going_to_sleep.append(
    robot.snapshot().is_move_playing
    )

    run_one_tick(
        RobotCommand(T_world_head=np.eye(4), antennas_rad=np.zeros(2)), fake_reachy_mini, robot
    )

    assert playing_while_going_to_sleep == [True]


class FakeClock:
    """Stands in for the time module: time moves only when told, or when slept."""

    def __init__(self, now: float) -> None:
        self.now = now
        self.slept_s: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept_s.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    """Freeze RobotController's clock at 0 s."""
    fake = FakeClock(now=0.0)
    monkeypatch.setattr("reachy_alive.control.robot_controller.time", fake)
    return fake


def test_an_early_tick_sleeps_until_the_next_one_is_due(clock):
    clock.now = 0.015

    due_at = RobotController(MagicMock(), MagicMock(), MagicMock())._wait_for_next_tick(0.020)

    assert clock.slept_s == [pytest.approx(0.005)]
    assert due_at == 0.020


def test_a_tick_late_by_less_than_one_slot_is_followed_at_once(clock, caplog):
    clock.now = 0.030

    due_at = RobotController(MagicMock(), MagicMock(), MagicMock())._wait_for_next_tick(0.020)

    assert clock.slept_s == []
    assert due_at == 0.020  # the next one is due at 40 ms
    assert caplog.records == []


def test_a_tick_late_by_a_whole_slot_skips_it_and_says_so(clock, caplog):
    clock.now = 0.045

    due_at = RobotController(MagicMock(), MagicMock(), MagicMock())._wait_for_next_tick(0.020)

    assert clock.slept_s == []
    assert due_at == pytest.approx(0.040)  # 20 ms gone, the next one is due at 60 ms
    assert "Skipped 1 ticks (25 ms late)" in caplog.text


def test_a_long_stall_is_followed_by_one_tick_not_a_burst(clock, caplog):
    clock.now = 0.200

    due_at = RobotController(MagicMock(), MagicMock(), MagicMock())._wait_for_next_tick(0.020)

    assert clock.slept_s == []
    assert due_at == pytest.approx(0.200)  # the next one is due at 220 ms
    assert "Skipped 9 ticks" in caplog.text


def test_robot_command_hands_its_sounds_to_the_sound_player(fake_reachy_mini):
    sneeze = Path("/local/sneeze.wav")
    sound_player = MagicMock()
    controller = RobotController(MagicMock(), MagicMock(), sound_player)
    command = RobotCommand(T_world_head=np.eye(4), antennas_rad=np.zeros(2), sounds=(sneeze,))

    execute(controller, command, fake_reachy_mini, RobotState())

    sound_player.play.assert_called_once_with(sneeze)
    fake_reachy_mini.media.play_sound.assert_not_called()  # never from the loop


def test_the_sound_player_runs_as_long_as_the_loop_and_stops_before_sleep(fake_reachy_mini):
    sound_player = MagicMock()
    fake_reachy_mini.attach_mock(sound_player, "sound_player")
    motion_generator = MagicMock()
    motion_generator.tick.side_effect = RuntimeError("a tick failed")

    with pytest.raises(RuntimeError):
        RobotController(MagicMock(), motion_generator, sound_player).run(
            fake_reachy_mini, State(), threading.Event()
        )

    calls = [name for name, _, _ in fake_reachy_mini.mock_calls]
    assert calls.index("wake_up") < calls.index("sound_player.start")
    assert calls.index("sound_player.stop") < calls.index("goto_sleep")


def test_breathing_leaves_the_body_where_it_is(fake_reachy_mini):
    run_one_tick(RobotCommand(T_world_head=np.eye(4), antennas_rad=np.zeros(2)), fake_reachy_mini)

    assert fake_reachy_mini.set_target.call_args.kwargs["body_yaw"] == 0.0  # as measured


def test_robot_command_records_the_body_yaw_it_sends(fake_reachy_mini):
    robot = RobotState()

    run_one_tick(
        RobotCommand(T_world_head=np.eye(4), antennas_rad=np.zeros(2), body_yaw_world_rad=0.3),
        fake_reachy_mini,
        robot,
    )

    assert robot.snapshot().last_commanded_pose.body_yaw_world_rad == 0.3


def test_a_pose_from_a_move_counts_as_a_move_playing(fake_reachy_mini):
    robot = RobotState()
    controller = RobotController(MagicMock(), MagicMock(), MagicMock())

    execute(
        controller,
        RobotCommand(T_world_head=np.eye(4), antennas_rad=np.zeros(2), from_move=True),
        fake_reachy_mini,
        robot,
    )

    assert robot.snapshot().is_move_playing is True


def test_the_first_pose_after_a_move_ends_it(fake_reachy_mini):
    robot = RobotState()
    controller = RobotController(MagicMock(), MagicMock(), MagicMock())
    from_move = RobotCommand(T_world_head=np.eye(4), antennas_rad=np.zeros(2), from_move=True)
    breathing = RobotCommand(T_world_head=np.eye(4), antennas_rad=np.zeros(2))

    execute(controller, from_move, fake_reachy_mini, robot)
    assert robot.snapshot().last_move_ended_at is None  # not while the move plays
    execute(controller, breathing, fake_reachy_mini, robot)

    assert robot.snapshot().is_move_playing is False
    assert robot.snapshot().last_move_ended_at is not None


def test_breathing_alone_never_ends_a_move(fake_reachy_mini):
    robot = RobotState()
    controller = RobotController(MagicMock(), MagicMock(), MagicMock())

    for _ in range(3):
        execute(
            controller,
            RobotCommand(T_world_head=np.eye(4), antennas_rad=np.zeros(2)),
            fake_reachy_mini,
            robot,
        )

    assert robot.snapshot().last_move_ended_at is None


def test_each_tick_reads_where_the_head_is_before_deciding(fake_reachy_mini):
    measured = np.eye(4)
    measured[0, 3] = 0.03
    fake_reachy_mini.get_current_head_pose.return_value = measured
    action_selector = MagicMock()
    stop_event = threading.Event()
    motion_generator = MagicMock()
    motion_generator.tick.side_effect = lambda *args: stop_event.set() or RobotCommand(
        T_world_head=np.eye(4), antennas_rad=np.zeros(2)
    )

    RobotController(action_selector, motion_generator, MagicMock()).run(
        fake_reachy_mini, State(), stop_event
    )

    snapshot, _ = action_selector.choose.call_args.args
    assert snapshot.robot.measured_poses[-1].T_world_head[0, 3] == 0.03


class ListRecorder:
    """Keeps what it is asked to record."""

    def __init__(self) -> None:
        self.events: list = []

    def record(self, kind, event) -> None:
        self.events.append((kind, event))


def test_the_loop_records_the_poses_measured_and_sent_and_the_moves(fake_reachy_mini):
    fake_reachy_mini.get_current_head_pose.return_value = np.eye(4)
    recorder = ListRecorder()
    stop_event = threading.Event()
    motion_generator = MagicMock()
    motion_generator.tick.side_effect = lambda *args: stop_event.set() or RobotCommand(
        T_world_head=np.eye(4), antennas_rad=np.zeros(2)
    )

    RobotController(MagicMock(), motion_generator, MagicMock(), recorder).run(
        fake_reachy_mini, State(), stop_event
    )

    kinds = [kind for kind, _ in recorder.events]
    # Waking up, one tick read then written, going to sleep.
    assert kinds == ["move", "move", "measured_pose", "commanded_pose", "move"]
    assert [event["is_move_playing"] for kind, event in recorder.events if kind == "move"] == [
        True,
        False,
        True,
    ]
