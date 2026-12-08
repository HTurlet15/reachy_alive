"""Tests for FacePresenceDetector and its FaceFilter, fed with 5 images per second."""

import math
from dataclasses import replace

import numpy as np
import pytest

from reachy_alive.control.commands import MeasuredPose
from reachy_alive.frames import T_HEAD_CAMERA, yaw_rotation
from reachy_alive.perception.vision.face_presence_detector import (
    FaceFilter,
    FacePresenceDetector,
)
from reachy_alive.perception.vision.vision_measurements import (
    CameraInfo,
    FaceDetection,
    VisionMeasurements,
)
from reachy_alive.state.robot_state import RobotState
from reachy_alive.state.vision_facts import FaceTrack, VisionFacts
from tests.perception.fake_robot import STILL_ROBOT, FakeRobot

FRAME_PERIOD_S = 0.2
CAMERA = CameraInfo(width_px=320, height_px=180, focal_px=140.0)
STRAIGHT_AHEAD = np.eye(4)
WHOLE_IMAGE = (0.0, 0.0, float(CAMERA.width_px), float(CAMERA.height_px))


def face_at(
    distance_m: float, nose_x_px: float = 160.0, nose_y_px: float = 90.0
) -> FaceDetection:
    """A face distance_m away, its nose at these pixels (the image's center by default)."""
    width_px = CAMERA.focal_px * FacePresenceDetector.AVERAGE_FACE_WIDTH_M / distance_m
    return FaceDetection(
        box_image_px=(nose_x_px - width_px / 2, nose_y_px - width_px / 2, width_px, width_px),
        nose_image_px=(nose_x_px, nose_y_px),
        right_eye_image_px=(nose_x_px - width_px / 4, nose_y_px - width_px / 6),
        left_eye_image_px=(nose_x_px + width_px / 4, nose_y_px - width_px / 6),
        score=0.9,
    )


NEAR = face_at(1.0)
NEAR_MOVED = face_at(1.0, nose_x_px=200.0)  # 16° from NEAR: still the same face
NEARER = face_at(0.6, nose_x_px=80.0)
TOO_FAR = face_at(FacePresenceDetector.MAX_FACE_DISTANCE_M + 0.5)


def make_detector(robot=STILL_ROBOT) -> tuple[FacePresenceDetector, VisionFacts]:
    """Build a detector, and the facts it records into."""
    facts = VisionFacts()
    return FacePresenceDetector(facts, robot), facts


def seen(t, *faces) -> VisionMeasurements:
    """The measurements of one image taken at t."""
    return VisionMeasurements(perceived_at=t, camera=CAMERA, roi_image_px=WHOLE_IMAGE, faces=faces)


def in_world(face: FaceDetection):
    """Where the detector records face, seen with the head straight ahead."""
    return FacePresenceDetector.nose_world_m(face, seen(0.0, face), STRAIGHT_AHEAD)


def show(
    detector: FacePresenceDetector, start_s: float, duration_s: float, *faces: FaceDetection
) -> float:
    """Feed one image's measurements every FRAME_PERIOD_S for `duration_s`; return the end."""
    t = start_s
    while t < start_s + duration_s - 1e-9:
        detector.update(seen(t, *faces))
        t = round(t + FRAME_PERIOD_S, 6)
    return t


def test_no_face_seen_at_first():
    _, facts = make_detector()
    assert not facts.snapshot().is_face_in_view


def test_a_face_glimpsed_does_not_appear():
    detector, facts = make_detector()
    show(detector, 0.0, 0.2, NEAR)  # one stray image: a false positive
    show(detector, 0.2, 2.0)
    assert not facts.snapshot().is_face_in_view


def test_a_face_that_stays_appears_since_it_was_first_seen():
    detector, facts = make_detector()
    show(detector, 10.0, 1.0, NEAR)
    assert facts.snapshot().is_face_in_view
    assert facts.snapshot().last_face_appeared_at == 10.0
    assert facts.snapshot().last_face_track.position_world_m == in_world(NEAR)


def test_a_face_seen_with_gaps_does_not_appear():
    detector, facts = make_detector()
    for start_s in (0.0, 0.4, 0.8, 1.2):  # seen, missed, seen, missed…
        show(detector, start_s, 0.2, NEAR)
        show(detector, start_s + 0.2, 0.2)
    assert not facts.snapshot().is_face_in_view


def test_a_face_missed_briefly_stays_in_view():
    detector, facts = make_detector()
    t = show(detector, 0.0, 1.0, NEAR)
    t = show(detector, t, 0.6)  # the detector misses it: a false negative
    show(detector, t, 0.4, NEAR_MOVED)
    assert facts.snapshot().is_face_in_view
    assert facts.snapshot().last_face_appeared_at == 0.0
    assert facts.snapshot().last_face_loss_confirmed_at is None


def test_a_face_gone_for_long_is_lost_when_it_was_last_seen():
    detector, facts = make_detector()
    t = show(detector, 0.0, 1.0, NEAR)
    show(detector, t, 2.0)
    assert not facts.snapshot().is_face_in_view
    assert facts.snapshot().last_face_track is not None  # kept: where it was last seen
    assert facts.snapshot().last_face_track.perceived_at == t - FRAME_PERIOD_S


def test_a_lost_face_is_confirmed_disappear_after_s_after_the_first_image_without_it():
    detector, facts = make_detector()
    t = show(detector, 0.0, 1.0, NEAR)
    show(detector, t, 2.0)
    assert facts.snapshot().last_face_loss_confirmed_at == pytest.approx(
        t + FacePresenceDetector.DISAPPEAR_AFTER_S, abs=FRAME_PERIOD_S
    )


def test_a_face_too_far_is_ignored():
    detector, facts = make_detector()
    show(detector, 0.0, 2.0, TOO_FAR)
    assert not facts.snapshot().is_face_in_view


# How sure the face finder is


def test_a_face_the_finder_is_unsure_of_does_not_appear():
    detector, facts = make_detector()
    unsure = replace(NEAR, score=FacePresenceDetector.START_SCORE - 0.1)
    show(detector, 0.0, 2.0, unsure)
    assert not facts.snapshot().is_face_in_view


def test_a_face_in_view_is_kept_while_the_finder_is_less_sure():
    detector, facts = make_detector()
    t = show(detector, 0.0, 1.0, NEAR)
    less_sure = replace(NEAR_MOVED, score=FacePresenceDetector.END_SCORE + 0.05)
    show(detector, t, 2.0, less_sure)
    assert facts.snapshot().is_face_in_view
    assert facts.snapshot().last_face_appeared_at == 0.0
    assert facts.snapshot().last_face_loss_confirmed_at is None


def test_a_face_in_view_is_lost_once_the_finder_is_too_unsure():
    detector, facts = make_detector()
    t = show(detector, 0.0, 1.0, NEAR)
    too_unsure = replace(NEAR, score=FacePresenceDetector.END_SCORE - 0.05)
    show(detector, t, 2.0, too_unsure)
    assert not facts.snapshot().is_face_in_view


def test_the_nearest_face_is_the_main_one():
    detector, facts = make_detector()
    show(detector, 0.0, 1.0, NEARER, NEAR)  # the sense sorts faces nearest first
    assert facts.snapshot().last_face_track.position_world_m == in_world(NEARER)


# The same face


def test_a_nearer_face_does_not_take_over_the_face_in_view():
    detector, facts = make_detector()
    t = show(detector, 0.0, 1.0, NEAR)
    show(detector, t, 2.0, NEARER, NEAR)  # a phone held up, nearer
    assert facts.snapshot().last_face_track.position_world_m == in_world(NEAR)


def test_the_face_in_view_is_the_one_nearest_where_it_is_tracked():
    detector, facts = make_detector()
    t = show(detector, 0.0, 1.0, NEAR)
    show(detector, t, 0.4, NEARER, NEAR_MOVED)
    assert facts.snapshot().last_face_track.position_world_m != in_world(NEARER)
    assert facts.snapshot().is_face_in_view
    assert facts.snapshot().last_face_appeared_at == 0.0


def test_a_face_in_view_seen_only_far_from_where_it_was_is_lost_then_the_other_found():
    detector, facts = make_detector()
    t = show(detector, 0.0, 1.0, NEAR)
    show(detector, t, 2.0, NEARER)  # someone else only
    assert facts.snapshot().last_face_loss_confirmed_at == pytest.approx(  # the first face was lost
        t + FacePresenceDetector.DISAPPEAR_AFTER_S, abs=FRAME_PERIOD_S
    )
    assert facts.snapshot().last_face_appeared_at > t  # found anew, as a new face
    assert facts.snapshot().last_face_track.position_world_m == in_world(NEARER)


def test_images_taken_while_the_robot_moves_itself_are_ignored():
    detector, facts = make_detector(FakeRobot(moving_during=((1.0, 3.0),)))
    t = show(detector, 0.0, 1.0, NEAR)
    show(detector, t, 2.0)  # the robot moves itself, the camera swings: no face in view
    assert facts.snapshot().is_face_in_view
    assert facts.snapshot().last_face_appeared_at == 0.0


def test_a_face_still_there_after_a_move_is_not_lost_at_once():
    detector, facts = make_detector(FakeRobot(moving_during=((1.0, 11.0),)))
    t = show(detector, 0.0, 1.0, NEAR)
    t = show(detector, t, 10.0)  # a long move
    t = show(detector, t, 0.2)  # the first image after the move misses the face
    show(detector, t, 0.4, NEAR)
    assert facts.snapshot().is_face_in_view
    assert facts.snapshot().last_face_appeared_at == 0.0
    assert facts.snapshot().last_face_loss_confirmed_at is None


def test_glimpses_on_either_side_of_a_move_do_not_add_up():
    detector, facts = make_detector(FakeRobot(moving_during=((0.2, 10.2),)))
    t = show(detector, 0.0, 0.2, NEAR)  # one stray image before the move
    t = show(detector, t, 10.0)  # the move
    show(detector, t, 0.2, NEAR)  # one image after it
    assert not facts.snapshot().is_face_in_view


def test_a_face_gone_during_a_move_is_lost_a_while_after_it():
    detector, facts = make_detector(FakeRobot(moving_during=((1.0, 11.0),)))
    t = show(detector, 0.0, 1.0, NEAR)
    t = show(detector, t, 10.0)  # the move
    show(detector, t, 2.0)  # nobody there once the move is over
    assert not facts.snapshot().is_face_in_view
    assert facts.snapshot().last_face_track.perceived_at == 0.8


def test_a_forgotten_face_is_no_longer_in_view_but_did_not_leave():
    detector, facts = make_detector()
    show(detector, 0.0, 1.0, NEAR)

    detector.forget()

    assert not facts.snapshot().is_face_in_view
    assert facts.snapshot().last_face_track is not None  # kept: where it was last seen
    # nobody left: the robot stopped looking
    assert facts.snapshot().last_face_loss_confirmed_at is None


def test_a_face_glimpsed_before_forgetting_must_be_seen_anew():
    detector, facts = make_detector()
    t = show(detector, 0.0, 0.2, NEAR)  # one image before the sense is switched off
    detector.forget()
    show(detector, t + 10.0, 0.2, NEAR)  # one image once it is back on
    assert not facts.snapshot().is_face_in_view


# From the image to the world


def head_turned_left_by(yaw_rad):
    """A head pose turned around the vertical axis."""
    cos, sin = math.cos(yaw_rad), math.sin(yaw_rad)
    return np.array([[cos, -sin, 0, 0], [sin, cos, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])


def test_a_face_at_the_center_of_the_image_is_ahead_of_the_camera():
    nose_world_m = FacePresenceDetector.nose_world_m(face_at(1.0), seen(0.0), STRAIGHT_AHEAD)

    camera_x_m, _, camera_z_m = T_HEAD_CAMERA[:3, 3]
    assert nose_world_m == pytest.approx((camera_x_m + 1.0, 0.0, camera_z_m))


def test_a_face_is_placed_from_where_the_head_was_measured():
    head = head_turned_left_by(math.radians(30))

    x_m, y_m, _ = FacePresenceDetector.nose_world_m(face_at(1.0), seen(0.0), head)

    assert math.degrees(math.atan2(y_m, x_m)) == pytest.approx(30.0)


def test_a_face_left_and_below_in_the_image_is_left_and_below_in_the_world():
    left_and_below = face_at(1.0, nose_x_px=160.0 - 140.0, nose_y_px=90.0 + 140.0)

    _, y_m, z_m = FacePresenceDetector.nose_world_m(left_and_below, seen(0.0), STRAIGHT_AHEAD)

    assert y_m == pytest.approx(1.0)  # one focal length aside, 1 m away: 1 m aside
    assert z_m < 0.0


def test_the_distance_comes_from_the_width_of_the_face():
    x_m, _, _ = FacePresenceDetector.nose_world_m(face_at(1.5), seen(0.0), STRAIGHT_AHEAD)

    camera_x_m = T_HEAD_CAMERA[0, 3]
    assert x_m == pytest.approx(camera_x_m + 1.5)


# Tracked from image to image (FaceFilter)


def test_the_face_in_view_is_tracked_since_the_latest_image():
    detector, facts = make_detector()

    show(detector, 0.0, 1.0, NEAR)

    assert facts.snapshot().last_face_track.perceived_at == 0.8
    assert facts.snapshot().last_face_track.velocity_world_m_s == pytest.approx((0.0, 0.0, 0.0))


def test_the_tracking_starts_over_after_a_move():
    detector, facts = make_detector(FakeRobot(moving_during=((1.0, 2.0),)))
    t = show(detector, 0.0, 1.0, NEAR)
    t = show(detector, t, 1.0, NEAR)  # the move
    far_aside = face_at(1.0, nose_x_px=20.0)  # one focal length aside: 1 m

    show(detector, t, 0.2, far_aside)

    # taken as seen, not skipped
    assert facts.snapshot().last_face_track.position_world_m == in_world(far_aside)


# FaceFilter, alone: fed with a face seen 5 times per second


def nose_at(y_m: float) -> tuple[float, float, float]:
    """A face 1 m ahead, y_m to the left."""
    return (1.0, y_m, 0.0)


def follow(face_filter: FaceFilter, ys_m: list[float], start_s: float = 0.0) -> FaceTrack:
    """Show the filter one face per image, at these y; return where it tracks the last one."""
    for i, y_m in enumerate(ys_m):
        tracked = face_filter.update(nose_at(y_m), start_s + i * FRAME_PERIOD_S)
    return tracked


def test_the_first_face_is_taken_as_seen_and_still():
    tracked = follow(FaceFilter(), [0.2])

    assert tracked.position_world_m == nose_at(0.2)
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
        face_filter.update(nose_at(y_m), i * FRAME_PERIOD_S).position_world_m[1]
        for i, y_m in enumerate(jitter_m)
    ]

    assert max(tracked_m[10:]) - min(tracked_m[10:]) < 0.02


def test_one_face_far_from_the_prediction_is_skipped():
    face_filter = FaceFilter()
    follow(face_filter, [0.2] * 5)

    tracked = face_filter.update(nose_at(0.2 + 2 * FaceFilter.GATE_M), 5 * FRAME_PERIOD_S)

    assert tracked.position_world_m[1] == pytest.approx(0.2)


def test_a_face_far_from_the_prediction_twice_in_a_row_starts_over_there():
    face_filter = FaceFilter()
    follow(face_filter, [0.2] * 5)
    far_m = 0.2 + 2 * FaceFilter.GATE_M

    tracked = follow(face_filter, [far_m, far_m], start_s=5 * FRAME_PERIOD_S)

    assert tracked.position_world_m == nose_at(far_m)
    assert tracked.velocity_world_m_s == (0.0, 0.0, 0.0)


def test_a_forgotten_face_starts_over():
    face_filter = FaceFilter()
    follow(face_filter, [0.04 * i for i in range(10)])

    face_filter.forget()
    tracked = face_filter.update(nose_at(-0.5), 10.0)

    assert tracked.position_world_m == nose_at(-0.5)
    assert tracked.velocity_world_m_s == (0.0, 0.0, 0.0)


def test_without_a_face_it_predicts_nothing():
    assert FaceFilter().predicted_position_world_m_at(1.0) is None


def test_it_predicts_where_the_face_will_be_from_its_speed():
    face_filter = FaceFilter()
    face_filter.update((1.0, 0.0, 0.0), perceived_at=0.0)
    face_filter.update((1.0, 0.1, 0.0), perceived_at=0.2)

    later_y_m = face_filter.predicted_position_world_m_at(0.4)[1]
    assert later_y_m > face_filter.predicted_position_world_m_at(0.2)[1]  # moving left


# Each image is placed with the head pose measured when it was taken


HEAD_TURNED_LEFT = yaw_rotation(math.radians(90))
NEAR_AHEAD = face_at(1.0)


def robot_measured(*poses: tuple[float, np.ndarray]) -> RobotState:
    """A robot whose head was measured at these (instant, pose) pairs."""
    robot = RobotState()
    for at, T_world_head in poses:
        robot.record_measured_pose(MeasuredPose(at=at, T_world_head=T_world_head))
    return robot


def test_an_image_is_placed_with_the_head_pose_measured_when_it_was_taken():
    # Each image: the head was turned left when it was taken, straight ahead 40 ms later.
    image_times_s = [round(i * FRAME_PERIOD_S, 6) for i in range(4)]
    robot = robot_measured(
        *[
            pose
            for t in image_times_s
            for pose in ((t, HEAD_TURNED_LEFT), (t + 0.04, STRAIGHT_AHEAD))
        ]
    )
    facts = VisionFacts()
    detector = FacePresenceDetector(facts, robot)

    for t in image_times_s:
        detector.update(seen(t, NEAR_AHEAD))

    _, y_m, _ = facts.snapshot().last_face_track.position_world_m
    assert y_m > 0.5  # on the left, where the turned head saw it; straight ahead would be y = 0


def test_with_no_pose_measured_near_the_image_the_latest_one_places_it():
    robot = robot_measured((-5.0, HEAD_TURNED_LEFT))  # long before every image
    facts = VisionFacts()
    detector = FacePresenceDetector(facts, robot)

    show(detector, 0.0, 1.0, NEAR_AHEAD)

    _, y_m, _ = facts.snapshot().last_face_track.position_world_m
    assert y_m > 0.5


def test_an_image_is_skipped_before_any_pose_is_measured():
    facts = VisionFacts()
    detector = FacePresenceDetector(facts, RobotState())

    show(detector, 0.0, 1.0, NEAR_AHEAD)

    assert not facts.snapshot().is_face_in_view
