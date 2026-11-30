"""Unit tests for frames: from the camera to the world."""

import math

import numpy as np
import pytest

from reachy_alive.brain.sensory_cortex.frames import T_HEAD_CAMERA, camera_to_world

STRAIGHT_AHEAD = np.eye(4)


def head_turned_left_by(yaw_rad):
    """A head pose turned around the vertical axis."""
    cos, sin = math.cos(yaw_rad), math.sin(yaw_rad)
    return np.array([[cos, -sin, 0, 0], [sin, cos, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])


def test_ahead_of_the_camera_is_ahead_of_the_robot_once_the_head_is_straight():
    point = camera_to_world(np.array([0.0, 0.0, 1.0]), STRAIGHT_AHEAD)

    camera_x_m, _, camera_z_m = T_HEAD_CAMERA[:3, 3]
    assert point == pytest.approx([camera_x_m + 1.0, 0.0, camera_z_m])


def test_right_of_the_camera_is_right_of_the_robot():
    point = camera_to_world(np.array([1.0, 0.0, 0.0]), STRAIGHT_AHEAD)

    assert point[1] == pytest.approx(-1.0)  # y points left


def test_below_in_the_image_is_below_in_the_world():
    point = camera_to_world(np.array([0.0, 1.0, 0.0]), STRAIGHT_AHEAD)

    assert point[2] < 0.0  # z points up


def test_a_point_ahead_of_a_head_turned_left_is_on_the_robot_s_left():
    point = camera_to_world(np.array([0.0, 0.0, 1.0]), head_turned_left_by(math.radians(90)))

    assert point[0] == pytest.approx(0.0, abs=1e-9)
    assert point[1] > 1.0  # 1 m, plus the camera's offset in the head
