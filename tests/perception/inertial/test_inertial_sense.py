"""Unit tests for InertialSense, with a fake robot whose inertial unit always reads the same."""

import logging
from unittest.mock import MagicMock

from reachy_alive.perception.inertial.inertial_sense import InertialSense
from reachy_alive.state.state import State

JOLT = {"accelerometer": [0.0, 0.0, 15.0]}


def make_sense(imu: dict | None) -> tuple[InertialSense, State]:
    """Build a sense on a fake robot that never moved."""
    reachy_mini = MagicMock()
    reachy_mini.imu = imu
    state = State()
    return InertialSense(reachy_mini, state.robot, state.settings), state


def test_the_measurements_hold_the_reading_and_its_time():
    sense, _ = make_sense(JOLT)

    measurements = sense.perceive(12.0)

    assert measurements.perceived_at == 12.0
    assert measurements.accelerometer == (0.0, 0.0, 15.0)
    assert measurements.robot_moving_itself is False


def test_the_measurements_say_when_a_move_plays():
    sense, state = make_sense(JOLT)
    state.robot.set_move_playing(True)

    assert sense.perceive(0.0).robot_moving_itself is True


def test_the_measurements_say_when_a_move_just_ended():
    sense, state = make_sense(JOLT)
    state.robot.set_move_playing(True)
    state.robot.set_move_playing(False)

    assert sense.perceive(state.robot.last_move_ended_at() + 0.1).robot_moving_itself is True


def test_without_data_there_are_no_measurements_and_it_says_so_once(caplog):
    sense, _ = make_sense(None)

    with caplog.at_level(logging.INFO):
        first, second = sense.perceive(1.0), sense.perceive(2.0)

    assert first is None and second is None
    assert caplog.text.count("No inertial unit data") == 1
