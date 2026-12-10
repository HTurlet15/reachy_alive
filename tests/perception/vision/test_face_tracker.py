"""Tests for FaceTracker and its FaceFilter, fed with a face seen 5 times per second."""

import math

import numpy as np
import pytest

from reachy_alive.frames import T_HEAD_CAMERA
from reachy_alive.perception.vision.face_tracker import FaceFilter, FaceTracker, NoseMeasurement
from reachy_alive.state.vision_facts import FaceTrack
from tests.perception.vision.faces import STRAIGHT_AHEAD, face_at, seen

FRAME_PERIOD_S = 0.2


# FaceTracker: which face seen is the one tracked


def track(tracker: FaceTracker, t: float, *faces, is_confirmed: bool = True) -> FaceTrack | None:
    """Show the tracker one image taken at t, the head straight ahead."""
    return tracker.track(list(faces), seen(t, *faces), STRAIGHT_AHEAD, is_confirmed)


def y_of(face) -> float:
    """Where a face seen with the head straight ahead is, sideways."""
    return float(FaceTracker.nose_measurement(face, seen(0.0), STRAIGHT_AHEAD).position_world_m[1])


AHEAD = face_at(1.0)
ASIDE = face_at(1.0, nose_x_px=120.0)  # 16 degrees to the left


def test_until_confirmed_it_takes_the_nearest_face():
    track_ = track(FaceTracker(), 0.0, ASIDE, AHEAD, is_confirmed=False)

    assert track_.position_world_m[1] == pytest.approx(y_of(ASIDE))


def test_once_confirmed_it_takes_the_face_it_tracks():
    tracker = FaceTracker()
    for i in range(5):
        track(tracker, i * FRAME_PERIOD_S, AHEAD)

    track_ = track(tracker, 5 * FRAME_PERIOD_S, ASIDE, AHEAD)

    assert track_.position_world_m[1] == pytest.approx(y_of(AHEAD), abs=0.01)


def test_once_confirmed_another_face_is_not_it():
    tracker = FaceTracker()
    for i in range(5):
        track(tracker, i * FRAME_PERIOD_S, AHEAD)

    assert track(tracker, 5 * FRAME_PERIOD_S, ASIDE) is None


def test_with_no_face_seen_it_returns_none():
    assert track(FaceTracker(), 0.0) is None


def test_a_face_too_far_is_ignored():
    assert track(FaceTracker(), 0.0, face_at(FaceTracker.MAX_FACE_DISTANCE_M + 0.5)) is None


# The measurement model: from the image to the world


def head_turned_left_by(yaw_rad):
    """A head pose turned around the vertical axis."""
    cos, sin = math.cos(yaw_rad), math.sin(yaw_rad)
    return np.array([[cos, -sin, 0, 0], [sin, cos, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])


def test_a_face_at_the_center_of_the_image_is_ahead_of_the_camera():
    nose_world_m = FaceTracker.nose_measurement(
        face_at(1.0), seen(0.0), STRAIGHT_AHEAD
    ).position_world_m

    camera_x_m, _, camera_z_m = T_HEAD_CAMERA[:3, 3]
    assert nose_world_m == pytest.approx((camera_x_m + 1.0, 0.0, camera_z_m))


def test_a_face_is_placed_from_where_the_head_was_measured():
    head = head_turned_left_by(math.radians(30))

    x_m, y_m, _ = FaceTracker.nose_measurement(face_at(1.0), seen(0.0), head).position_world_m

    assert math.degrees(math.atan2(y_m, x_m)) == pytest.approx(30.0)


def test_a_face_left_and_below_in_the_image_is_left_and_below_in_the_world():
    left_and_below = face_at(1.0, nose_x_px=160.0 - 140.0, nose_y_px=90.0 + 140.0)

    _, y_m, z_m = FaceTracker.nose_measurement(
        left_and_below, seen(0.0), STRAIGHT_AHEAD
    ).position_world_m

    assert y_m == pytest.approx(1.0)  # one focal length aside, 1 m away: 1 m aside
    assert z_m < 0.0


def test_the_distance_comes_from_the_width_of_the_face():
    x_m, _, _ = FaceTracker.nose_measurement(
        face_at(1.5), seen(0.0), STRAIGHT_AHEAD
    ).position_world_m

    camera_x_m = T_HEAD_CAMERA[0, 3]
    assert x_m == pytest.approx(camera_x_m + 1.5)


def noise_of(face, head=STRAIGHT_AHEAD) -> np.ndarray:
    """How noisy a face seen is, in the world frame: the standard deviation on x, y and z."""
    noise_m2 = FaceTracker.nose_measurement(face, seen(0.0), head).noise_world_m2
    return np.sqrt(np.diag(noise_m2))


def test_a_face_is_noisier_in_depth_than_sideways():
    x_m, y_m, z_m = noise_of(face_at(1.0))

    assert x_m > 4 * y_m  # the head straight ahead: depth is x
    assert y_m == pytest.approx(z_m)


def test_the_noise_grows_with_the_distance():
    near_m, far_m = noise_of(face_at(1.0)), noise_of(face_at(2.0))

    assert far_m[0] == pytest.approx(4 * near_m[0], rel=0.01)  # depth: with its square
    assert far_m[1] == pytest.approx(2 * near_m[1], rel=0.01)  # sideways: with it


def test_the_noise_turns_with_the_head():
    turned = head_turned_left_by(math.radians(90))

    x_m, y_m, _ = noise_of(face_at(1.0), turned)

    assert y_m > 4 * x_m  # looking left: depth is y


# FaceFilter, alone: a Kalman filter


def nose_at(y_m: float, z_m: float = 0.0) -> NoseMeasurement:
    """A face 1 m ahead, y_m to the left and z_m up, seen to within 1 cm."""
    return NoseMeasurement(np.array((1.0, y_m, z_m)), (0.01**2) * np.eye(3))


def see(face_filter: FaceFilter, nose: NoseMeasurement, perceived_at: float) -> FaceTrack:
    """Show the filter one face, with its own prediction, as the tracker does."""
    return face_filter.update(nose, face_filter.predict(perceived_at), perceived_at)


def follow(face_filter: FaceFilter, ys_m: list[float], start_s: float = 0.0) -> FaceTrack:
    """Show the filter one face per image, at these y; return where it tracks the last one."""
    for i, y_m in enumerate(ys_m):
        tracked = see(face_filter, nose_at(y_m), start_s + i * FRAME_PERIOD_S)
    return tracked


def test_the_first_face_is_taken_as_seen_and_still():
    tracked = follow(FaceFilter(), [0.2])

    assert tracked.position_world_m == pytest.approx((1.0, 0.2, 0.0))
    assert tracked.velocity_world_m_s == (0.0, 0.0, 0.0)


def test_a_still_face_is_tracked_still():
    tracked = follow(FaceFilter(), [0.2] * 10)

    assert tracked.position_world_m[1] == pytest.approx(0.2)
    assert tracked.velocity_world_m_s[1] == pytest.approx(0.0)


def test_a_face_moving_steadily_is_tracked_with_its_speed():
    walking_m = [0.04 * i for i in range(30)]  # 4 cm per image: 0.2 m/s

    tracked = follow(FaceFilter(), walking_m)

    assert tracked.velocity_world_m_s[1] == pytest.approx(0.2, abs=0.01)
    assert tracked.position_world_m[1] == pytest.approx(walking_m[-1], abs=0.01)


def test_a_jittering_face_is_tracked_steadier_than_seen():
    jitter_m = [0.2 + (0.01 if i % 2 else -0.01) for i in range(20)]  # 2 cm back and forth
    face_filter = FaceFilter()

    tracked_m = [
        see(face_filter, nose_at(y_m), i * FRAME_PERIOD_S).position_world_m[1]
        for i, y_m in enumerate(jitter_m)
    ]

    assert max(tracked_m[10:]) - min(tracked_m[10:]) < 0.02


def test_a_face_that_stops_after_rising_is_still_the_face_tracked():
    """Standing up: rising at 0.8 m/s, then still. The alpha-beta filter lost it here."""
    face_filter = FaceFilter()
    period_s = 0.067
    heights_m = [0.8 * period_s * i for i in range(8)] + [0.8 * period_s * 7] * 15

    for i, z_m in enumerate(heights_m):
        prediction = face_filter.predict(i * period_s)
        nose = nose_at(0.0, z_m)
        if prediction is not None:
            assert FaceFilter.gap(nose, prediction) <= FaceFilter.GATE
        face_filter.update(nose, prediction, i * period_s)


def test_the_longer_without_a_correction_the_less_sure_it_is():
    face_filter = FaceFilter()
    follow(face_filter, [0.2] * 10)
    last_s = 9 * FRAME_PERIOD_S

    soon = face_filter.predict(last_s + FRAME_PERIOD_S)
    later = face_filter.predict(last_s + 1.0)

    assert np.trace(later.covariance) > np.trace(soon.covariance)


def test_a_face_outside_the_gate_starts_over_there():
    face_filter = FaceFilter()
    follow(face_filter, [0.2] * 5)

    tracked = see(face_filter, nose_at(0.8), 5 * FRAME_PERIOD_S)

    assert tracked.position_world_m == pytest.approx((1.0, 0.8, 0.0))
    assert tracked.velocity_world_m_s == (0.0, 0.0, 0.0)


def test_a_forgotten_face_starts_over():
    face_filter = FaceFilter()
    follow(face_filter, [0.04 * i for i in range(10)])

    face_filter.forget()
    tracked = see(face_filter, nose_at(-0.5), 10.0)

    assert tracked.position_world_m == pytest.approx((1.0, -0.5, 0.0))
    assert tracked.velocity_world_m_s == (0.0, 0.0, 0.0)


def test_without_a_face_it_predicts_nothing():
    assert FaceFilter().predict(1.0) is None


def test_it_predicts_where_the_face_will_be_from_its_speed():
    face_filter = FaceFilter()
    follow(face_filter, [0.04 * i for i in range(10)])
    last_s = 9 * FRAME_PERIOD_S

    later_y_m = face_filter.predict(last_s + 0.4).position_world_m[1]

    assert later_y_m > face_filter.predict(last_s).position_world_m[1]  # moving left
