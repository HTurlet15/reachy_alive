"""Unit tests for frames: from the image to the camera, to the world, and back to a direction."""

import math

import numpy as np
import pytest

from reachy_alive.frames import (
    T_HEAD_CAMERA,
    angle_between_rad,
    camera_to_world,
    direction_of,
    head_pose_world,
    image_to_camera,
)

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


# From pixels to points in the camera frame: a 320 x 180 image, 200 px of focal length

WIDTH_PX, HEIGHT_PX, FOCAL_PX = 320, 180, 200.0


def test_the_center_of_the_image_is_straight_ahead_of_the_camera():
    point = image_to_camera(160.0, 90.0, 2.0, WIDTH_PX, HEIGHT_PX, FOCAL_PX)

    assert point == pytest.approx([0.0, 0.0, 2.0])


def test_one_focal_length_right_of_the_center_is_as_far_right_as_ahead():
    point = image_to_camera(160.0 + FOCAL_PX, 90.0, 2.0, WIDTH_PX, HEIGHT_PX, FOCAL_PX)

    assert point == pytest.approx([2.0, 0.0, 2.0])  # the camera frame's x points right


def test_below_the_center_is_below_the_camera_s_axis():
    point = image_to_camera(160.0, 90.0 + FOCAL_PX, 2.0, WIDTH_PX, HEIGHT_PX, FOCAL_PX)

    assert point == pytest.approx([0.0, 2.0, 2.0])  # the camera frame's y points down


# From a point in the world to a direction, and between two directions


def test_a_point_straight_ahead_is_in_no_direction():
    assert direction_of((2.0, 0.0, 0.0)) == pytest.approx((0.0, 0.0))


def test_a_point_on_the_left_and_above_is_a_positive_yaw_and_a_negative_pitch():
    yaw_rad, pitch_rad = direction_of((1.0, 1.0, math.sqrt(2.0)))

    assert yaw_rad == pytest.approx(math.radians(45))  # left: positive
    assert pitch_rad == pytest.approx(math.radians(-45))  # up: negative, like the SDK


def test_the_angle_between_two_points_is_seen_from_the_origin():
    assert angle_between_rad((1.0, 0.0, 0.0), (3.0, 3.0, 0.0)) == pytest.approx(math.radians(45))


# The head pose sent: an offset, turned toward the look direction


def test_an_offset_turned_nowhere_is_unchanged():
    offset = head_turned_left_by(0.3)

    np.testing.assert_allclose(head_pose_world(offset, 0.0, 0.0), offset)


def test_an_offset_is_turned_by_the_look_direction():
    turned = head_pose_world(np.eye(4), math.radians(30), 0.0)

    np.testing.assert_allclose(turned, head_turned_left_by(math.radians(30)), atol=1e-12)
