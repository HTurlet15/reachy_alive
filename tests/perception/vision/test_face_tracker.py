"""Tests for FaceTracker and its FaceFilter, fed with a face seen 5 times per second."""

import pytest

from reachy_alive.perception.vision.face_tracker import FaceFilter, FaceTracker
from reachy_alive.state.vision_facts import FaceTrack

FRAME_PERIOD_S = 0.2


# FaceTracker: which face seen is the one tracked


def test_until_confirmed_it_takes_the_nearest_face():
    tracker = FaceTracker()
    tracker.track([nose_at(0.0)], 0.0, is_confirmed=False)

    track = tracker.track([nose_at(-0.2), nose_at(0.0)], 0.2, is_confirmed=False)

    assert track.position_world_m[1] == pytest.approx(-0.1)  # moved toward the first face


def test_once_confirmed_it_takes_the_face_nearest_its_prediction():
    tracker = FaceTracker()
    tracker.track([nose_at(0.0)], 0.0, is_confirmed=False)

    track = tracker.track([nose_at(-0.2), nose_at(0.0)], 0.2, is_confirmed=True)

    assert track.position_world_m[1] == pytest.approx(0.0)


def test_once_confirmed_another_face_is_not_it():
    tracker = FaceTracker()
    tracker.track([nose_at(0.0)], 0.0, is_confirmed=False)

    assert tracker.track([nose_at(-0.8)], 0.2, is_confirmed=True) is None


def test_with_no_face_seen_it_returns_none():
    assert FaceTracker().track([], 0.0, is_confirmed=False) is None


# FaceFilter, alone


def nose_at(y_m: float) -> tuple[float, float, float]:
    """A face 1 m ahead, y_m to the left."""
    return (1.0, y_m, 0.0)


def see(face_filter: FaceFilter, nose_world_m, perceived_at: float) -> FaceTrack:
    """Show the filter one face, with its own prediction, as the tracker does."""
    predicted_world_m = face_filter.predicted_position_world_m_at(perceived_at)
    return face_filter.update(nose_world_m, predicted_world_m, perceived_at)


def follow(face_filter: FaceFilter, ys_m: list[float], start_s: float = 0.0) -> FaceTrack:
    """Show the filter one face per image, at these y; return where it tracks the last one."""
    for i, y_m in enumerate(ys_m):
        tracked = see(face_filter, nose_at(y_m), start_s + i * FRAME_PERIOD_S)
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
        see(face_filter, nose_at(y_m), i * FRAME_PERIOD_S).position_world_m[1]
        for i, y_m in enumerate(jitter_m)
    ]

    assert max(tracked_m[10:]) - min(tracked_m[10:]) < 0.02


def test_one_face_far_from_the_prediction_is_skipped():
    face_filter = FaceFilter()
    follow(face_filter, [0.2] * 5)

    tracked = see(face_filter, nose_at(0.2 + 2 * FaceFilter.GATE_M), 5 * FRAME_PERIOD_S)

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
    tracked = see(face_filter, nose_at(-0.5), 10.0)

    assert tracked.position_world_m == nose_at(-0.5)
    assert tracked.velocity_world_m_s == (0.0, 0.0, 0.0)


def test_without_a_face_it_predicts_nothing():
    assert FaceFilter().predicted_position_world_m_at(1.0) is None


def test_it_predicts_where_the_face_will_be_from_its_speed():
    face_filter = FaceFilter()
    see(face_filter, (1.0, 0.0, 0.0), 0.0)
    see(face_filter, (1.0, 0.1, 0.0), 0.2)

    later_y_m = face_filter.predicted_position_world_m_at(0.4)[1]
    assert later_y_m > face_filter.predicted_position_world_m_at(0.2)[1]  # moving left
