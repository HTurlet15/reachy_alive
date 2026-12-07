"""Unit tests for HeadTrajectory: where the head points at each moment, and the two frames."""

import math

import numpy as np
import pytest
from reachy_mini.utils import create_head_pose

from reachy_alive.control.head_trajectory import HeadTrajectory
from reachy_alive.decision.proposal import LookAt

LEFT = math.radians(30)
DOWN = math.radians(10)
SOME_POSE = np.array(
    [[1.0, 0.0, 0.0, 0.01], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.02], [0.0, 0.0, 0.0, 1.0]]
)


def yaw_of(pose):
    return math.atan2(pose[1, 0], pose[0, 0])


def turned_by(yaw_rad):
    cos, sin = math.cos(yaw_rad), math.sin(yaw_rad)
    return np.array([[cos, -sin, 0, 0], [sin, cos, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])


def tilted_by(pitch_rad):
    cos, sin = math.cos(pitch_rad), math.sin(pitch_rad)
    return np.array([[cos, 0, sin, 0], [0, 1, 0, 0], [-sin, 0, cos, 0], [0, 0, 0, 1]])


def test_it_starts_straight_ahead():
    trajectory = HeadTrajectory()

    np.testing.assert_allclose(trajectory.head_pose_at(SOME_POSE, now=5.0), SOME_POSE)


def test_a_target_is_new_until_it_is_set():
    trajectory = HeadTrajectory()
    look_left = LookAt(yaw_world_rad=LEFT, pitch_world_rad=0.0, duration_s=1.0)

    assert trajectory.is_new_target(look_left)
    trajectory.set_target(look_left, now=0.0)
    assert not trajectory.is_new_target(look_left)


def test_the_same_place_with_another_duration_is_not_a_new_target():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_world_rad=LEFT, pitch_world_rad=0.0, duration_s=1.0), now=0.0)

    assert not trajectory.is_new_target(
        LookAt(yaw_world_rad=LEFT, pitch_world_rad=0.0, duration_s=2.0)
    )


def test_head_pose_at_turns_an_offset_where_the_head_looks():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_world_rad=LEFT, pitch_world_rad=0.0, duration_s=1.0), now=0.0)

    assert yaw_of(trajectory.head_pose_at(SOME_POSE, now=0.5)) == pytest.approx(LEFT / 2)
    assert yaw_of(trajectory.head_pose_at(SOME_POSE, now=1.0)) == pytest.approx(LEFT)


def test_a_new_target_sets_off_from_where_the_head_points_then():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_world_rad=LEFT, pitch_world_rad=0.0, duration_s=1.0), now=0.0)
    halfway = yaw_of(trajectory.head_pose_at(SOME_POSE, now=0.5))

    trajectory.set_target(LookAt(yaw_world_rad=-LEFT, pitch_world_rad=0.0, duration_s=1.0), now=0.5)

    assert yaw_of(trajectory.head_pose_at(SOME_POSE, now=0.5)) == pytest.approx(halfway)
    assert yaw_of(trajectory.head_pose_at(SOME_POSE, now=1.5)) == pytest.approx(-LEFT)


def test_it_tells_where_the_head_is_going_and_how_long_it_takes():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_world_rad=LEFT, pitch_world_rad=0.0, duration_s=1.5), now=0.0)

    assert trajectory.target_yaw_world_rad() == LEFT
    assert trajectory.time_to_target_s() == 1.5


# Up and down


def test_a_positive_pitch_tilts_the_head_down_like_the_sdk():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_world_rad=0.0, pitch_world_rad=DOWN, duration_s=0.0), now=0.0)

    looking_down = trajectory.head_pose_at(np.eye(4), now=0.0)

    sdk_looking_down = create_head_pose(pitch=10.0, degrees=True)
    np.testing.assert_allclose(looking_down[:3, :3], sdk_looking_down[:3, :3], atol=1e-9)


def test_head_pose_at_tilts_then_turns():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_world_rad=LEFT, pitch_world_rad=DOWN, duration_s=0.0), now=0.0)

    np.testing.assert_allclose(
        trajectory.head_pose_at(SOME_POSE, now=0.0), turned_by(LEFT) @ tilted_by(DOWN) @ SOME_POSE
    )


def test_yaw_and_pitch_ease_together_and_arrive_together():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_world_rad=LEFT, pitch_world_rad=DOWN, duration_s=1.0), now=0.0)

    np.testing.assert_allclose(
        trajectory.head_pose_at(SOME_POSE, now=0.5),
        turned_by(LEFT / 2) @ tilted_by(DOWN / 2) @ SOME_POSE,
        atol=1e-12,
    )


def test_a_new_pitch_alone_is_a_new_target():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_world_rad=LEFT, pitch_world_rad=0.0, duration_s=1.0), now=0.0)

    assert trajectory.is_new_target(
        LookAt(yaw_world_rad=LEFT, pitch_world_rad=DOWN, duration_s=1.0)
    )


# A new target mid-turn


def test_a_new_target_mid_turn_keeps_the_speed_the_head_had():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_world_rad=LEFT, pitch_world_rad=DOWN, duration_s=1.0), now=0.0)
    step_s = 0.02
    before = yaw_of(trajectory.head_pose_at(SOME_POSE, now=0.5 - step_s))
    at = yaw_of(trajectory.head_pose_at(SOME_POSE, now=0.5))

    trajectory.set_target(
        LookAt(yaw_world_rad=2 * LEFT, pitch_world_rad=0.0, duration_s=0.5), now=0.5
    )
    after = yaw_of(trajectory.head_pose_at(SOME_POSE, now=0.5 + step_s))

    # The step after is as large as the step before: no stop, no restart from zero.
    assert after - at == pytest.approx(at - before, rel=0.1)
