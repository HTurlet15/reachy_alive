"""Unit tests for RobotState."""

import time

import numpy as np

from reachy_alive.control.commands import CommandedPose
from reachy_alive.state.robot_state import RobotState


def test_no_move_is_playing_at_first():
    assert RobotState().snapshot().is_move_playing is False


def test_set_move_playing_records_whether_a_move_plays():
    robot = RobotState()

    robot.set_move_playing(True)
    assert robot.snapshot().is_move_playing is True

    robot.set_move_playing(False)
    assert robot.snapshot().is_move_playing is False


def test_no_move_ended_at_first():
    assert RobotState().snapshot().last_move_ended_at is None


def test_the_end_of_a_move_is_recorded():
    robot = RobotState()
    robot.set_move_playing(True)

    before = time.monotonic()
    robot.set_move_playing(False)

    assert before <= robot.snapshot().last_move_ended_at <= time.monotonic()


def test_starting_a_move_keeps_when_the_last_one_ended():
    robot = RobotState()
    robot.set_move_playing(False)
    ended_at = robot.snapshot().last_move_ended_at

    robot.set_move_playing(True)

    assert robot.snapshot().last_move_ended_at == ended_at


def test_a_still_robot_does_not_move_itself():
    assert RobotState().snapshot().is_moving_itself_at(10.0) is False


def test_the_robot_moves_itself_while_a_move_plays():
    robot = RobotState()
    robot.set_move_playing(True)

    assert robot.snapshot().is_moving_itself_at(time.monotonic()) is True


def test_the_robot_still_moves_itself_until_it_settles():
    robot = RobotState()
    robot.set_move_playing(True)
    robot.set_move_playing(False)
    ended_at = robot.snapshot().last_move_ended_at

    assert (
        robot.snapshot().is_moving_itself_at(ended_at + 0.3) is True
    )  # within SETTLE_AFTER_MOVE_S
    assert robot.snapshot().is_moving_itself_at(ended_at + 0.6) is False


def test_no_commanded_pose_at_first():
    assert RobotState().snapshot().last_commanded_pose is None


def test_record_commanded_pose_keeps_the_latest():
    robot = RobotState()
    first = CommandedPose(at=1.0, T_world_head=np.eye(4), antennas_rad=np.zeros(2))
    second = CommandedPose(at=2.0, T_world_head=np.eye(4), antennas_rad=np.ones(2))

    robot.record_commanded_pose(first)
    robot.record_commanded_pose(second)

    assert robot.snapshot().last_commanded_pose.at == 2.0
    assert np.array_equal(robot.snapshot().last_commanded_pose.antennas_rad, np.ones(2))
