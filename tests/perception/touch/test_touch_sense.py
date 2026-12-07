"""Unit tests for TouchSense, with a fake robot and poses recorded by hand."""

from unittest.mock import MagicMock

import numpy as np

from reachy_alive.control.commands import CommandedPose
from reachy_alive.perception.touch.touch_sense import TouchSense
from reachy_alive.state.state import State

SENT_RAD = np.array([-0.17, 0.17])  # [right, left]
MEASURED_RAD = [-0.15, 0.20]


def make_sense(pose_sent: bool = True) -> tuple[TouchSense, State]:
    """Build a sense on a fake robot that measures MEASURED_RAD."""
    reachy_mini = MagicMock()
    reachy_mini.get_present_antenna_joint_positions.return_value = MEASURED_RAD
    state = State()
    if pose_sent:
        state.robot.record_commanded_pose(CommandedPose(at=0.0, head=np.eye(4), antennas=SENT_RAD))
    return TouchSense(reachy_mini, state.robot, state.settings), state


def test_the_measurements_hold_where_the_antennas_were_sent_and_where_they_are():
    sense, _ = make_sense()

    measurements = sense.perceive(12.0)

    assert measurements.perceived_at == 12.0
    assert measurements.targets_rad == (-0.17, 0.17)
    assert measurements.measured_rad == (-0.15, 0.20)
    assert measurements.robot_moving_itself is False


def test_no_measurements_until_a_pose_was_sent():
    sense, _ = make_sense(pose_sent=False)

    assert sense.perceive(0.0) is None


def test_the_measurements_say_when_a_move_plays():
    sense, state = make_sense()
    state.robot.set_move_playing(True)

    assert sense.perceive(0.0).robot_moving_itself is True


def test_the_measurements_say_when_the_robot_just_moved_itself():
    sense, state = make_sense()
    state.robot.set_move_playing(True)
    state.robot.set_move_playing(False)
    ended_at = state.robot.last_move_ended_at()

    assert sense.perceive(ended_at + 0.3).robot_moving_itself is True  # within SETTLE_AFTER_MOVE_S
    assert sense.perceive(ended_at + 1.0).robot_moving_itself is False


def test_both_antennas_are_felt_at_first():
    sense, _ = make_sense()

    assert sense.perceive(0.0).antennas_enabled == (True, True)


def test_an_antenna_switched_off_from_the_page_is_not_felt():
    sense, state = make_sense()
    state.settings.set_sense_enabled("touch.right", False)

    assert sense.perceive(0.0).antennas_enabled == (False, True)


def test_each_antenna_is_named_after_the_touch_sense():
    sense, _ = make_sense()

    assert sense.names() == ["touch.right", "touch.left"]


def test_the_sense_runs_while_one_antenna_is_felt():
    sense, state = make_sense()
    state.settings.set_sense_enabled("touch.right", False)

    assert sense.is_enabled() is True


def test_the_sense_stops_once_both_antennas_are_switched_off():
    sense, state = make_sense()
    state.settings.set_sense_enabled("touch.right", False)
    state.settings.set_sense_enabled("touch.left", False)

    assert sense.is_enabled() is False
