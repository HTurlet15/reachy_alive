"""Unit tests for RobotState."""

import time

import numpy as np

from reachy_alive.control.commands import CommandedPose, MeasuredPose
from reachy_alive.state.robot_state import RobotSnapshot, RobotState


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


# The poses measured: where the body really was over the last seconds


def head_at_x(x_m):
    """A head pose moved x_m forward."""
    pose = np.eye(4)
    pose[0, 3] = x_m
    return pose


def test_no_pose_is_measured_at_first():
    assert RobotState().snapshot().measured_pose_at(1.0) is None


def test_the_pose_measured_nearest_the_instant_is_given():
    robot = RobotState()
    robot.record_measured_pose(MeasuredPose(at=1.00, T_world_head=head_at_x(0.1)))
    robot.record_measured_pose(MeasuredPose(at=1.02, T_world_head=head_at_x(0.2)))

    assert robot.snapshot().measured_pose_at(1.015).T_world_head[0, 3] == 0.2
    assert robot.snapshot().measured_pose_at(1.005).T_world_head[0, 3] == 0.1


def test_an_instant_far_from_every_pose_measured_is_not_known():
    robot = RobotState()
    robot.record_measured_pose(MeasuredPose(at=1.0, T_world_head=head_at_x(0.1)))
    gap_s = RobotSnapshot.MEASURED_POSE_MAX_GAP_S

    assert robot.snapshot().measured_pose_at(1.0 + gap_s + 0.01) is None


def test_only_the_last_poses_measured_are_kept():
    robot = RobotState()
    for tick in range(RobotSnapshot.MEASURED_POSES_KEPT + 10):
        robot.record_measured_pose(MeasuredPose(at=tick * 0.02, T_world_head=head_at_x(tick)))

    poses = robot.snapshot().measured_poses
    assert len(poses) == RobotSnapshot.MEASURED_POSES_KEPT
    assert poses[-1].T_world_head[0, 3] == RobotSnapshot.MEASURED_POSES_KEPT + 9


def test_a_pose_measured_is_kept_as_a_read_only_copy():
    robot, measured = RobotState(), head_at_x(0.1)
    robot.record_measured_pose(MeasuredPose(at=1.0, T_world_head=measured))

    measured[0, 3] = 0.5

    kept = robot.snapshot().measured_pose_at(1.0).T_world_head
    assert kept[0, 3] == 0.1
    assert not kept.flags.writeable
