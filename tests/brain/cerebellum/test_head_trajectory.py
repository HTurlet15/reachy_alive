"""Unit tests for HeadTrajectory: where the head points at each moment, and the two frames."""

import math

import numpy as np
import pytest

from reachy_alive.brain.basal_ganglia.proposal import LookAt
from reachy_alive.brain.cerebellum.head_trajectory import HeadTrajectory

LEFT = math.radians(30)
SOME_POSE = np.array(
    [[1.0, 0.0, 0.0, 0.01], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.02], [0.0, 0.0, 0.0, 1.0]]
)


def yaw_of(pose):
    return math.atan2(pose[1, 0], pose[0, 0])


def test_it_starts_straight_ahead():
    trajectory = HeadTrajectory()

    np.testing.assert_allclose(trajectory.local_to_world(SOME_POSE, now=5.0), SOME_POSE)


def test_a_target_is_new_until_it_is_set():
    trajectory = HeadTrajectory()
    look_left = LookAt(yaw_rad=LEFT, duration_s=1.0)

    assert trajectory.is_new_target(look_left)
    trajectory.set_target(look_left, now=0.0)
    assert not trajectory.is_new_target(look_left)


def test_the_same_place_with_another_duration_is_not_a_new_target():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_rad=LEFT, duration_s=1.0), now=0.0)

    assert not trajectory.is_new_target(LookAt(yaw_rad=LEFT, duration_s=2.0))


def test_local_to_world_points_a_pose_where_the_head_points():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_rad=LEFT, duration_s=1.0), now=0.0)

    assert yaw_of(trajectory.local_to_world(SOME_POSE, now=0.5)) == pytest.approx(LEFT / 2)
    assert yaw_of(trajectory.local_to_world(SOME_POSE, now=1.0)) == pytest.approx(LEFT)


def test_world_to_local_takes_it_back_straight_ahead():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_rad=LEFT, duration_s=1.0), now=0.0)

    in_world = trajectory.local_to_world(SOME_POSE, now=0.3)

    np.testing.assert_allclose(trajectory.world_to_local(in_world, now=0.3), SOME_POSE, atol=1e-12)


def test_a_new_target_sets_off_from_where_the_head_points_then():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_rad=LEFT, duration_s=1.0), now=0.0)
    halfway = yaw_of(trajectory.local_to_world(SOME_POSE, now=0.5))

    trajectory.set_target(LookAt(yaw_rad=-LEFT, duration_s=1.0), now=0.5)

    assert yaw_of(trajectory.local_to_world(SOME_POSE, now=0.5)) == pytest.approx(halfway)
    assert yaw_of(trajectory.local_to_world(SOME_POSE, now=1.5)) == pytest.approx(-LEFT)


def test_it_tells_where_the_head_is_going_and_how_long_it_takes():
    trajectory = HeadTrajectory()
    trajectory.set_target(LookAt(yaw_rad=LEFT, duration_s=1.5), now=0.0)

    assert trajectory.target_yaw_rad() == LEFT
    assert trajectory.time_to_target_s() == 1.5
