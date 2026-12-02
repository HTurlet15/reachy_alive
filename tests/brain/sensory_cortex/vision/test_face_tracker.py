"""Unit tests for FaceTracker, fed with a face seen 5 times per second."""

import pytest

from reachy_alive.brain.sensory_cortex.vision.face_tracker import FaceTracker
from reachy_alive.brain.sensory_cortex.vision.vision_facts import Face3D, TrackedFace

FRAME_PERIOD_S = 0.2


def face_at(y_m: float) -> Face3D:
    """A face 1 m ahead, y_m to the left."""
    return Face3D(x_m=1.0, y_m=y_m, z_m=0.0)


def follow(tracker: FaceTracker, ys_m: list[float], start_s: float = 0.0) -> TrackedFace:
    """Show the tracker one face per image, at these y; return where it tracks the last one."""
    for i, y_m in enumerate(ys_m):
        tracked = tracker.update(face_at(y_m), start_s + i * FRAME_PERIOD_S)
    return tracked


def test_the_first_face_is_taken_as_seen_and_still():
    tracked = follow(FaceTracker(), [0.2])

    assert tracked.position == face_at(0.2)
    assert tracked.velocity_m_s == (0.0, 0.0, 0.0)


def test_a_still_face_is_tracked_still():
    tracked = follow(FaceTracker(), [0.2] * 10)

    assert tracked.position.y_m == pytest.approx(0.2)
    assert tracked.velocity_m_s[1] == pytest.approx(0.0)


def test_a_face_moving_steadily_is_tracked_with_its_speed():
    walking_m = [0.04 * i for i in range(30)]  # 4 cm per image: 0.2 m/s

    tracked = follow(FaceTracker(), walking_m)

    assert tracked.velocity_m_s[1] == pytest.approx(0.2, abs=0.01)
    assert tracked.position.y_m == pytest.approx(walking_m[-1], abs=0.01)


def test_a_jittering_face_is_tracked_steadier_than_seen():
    jitter_m = [0.2 + (0.01 if i % 2 else -0.01) for i in range(20)]  # 2 cm back and forth
    tracker = FaceTracker()

    tracked_m = [
        tracker.update(face_at(y_m), i * FRAME_PERIOD_S).position.y_m
        for i, y_m in enumerate(jitter_m)
    ]

    assert max(tracked_m[10:]) - min(tracked_m[10:]) < 0.02


def test_one_face_far_from_the_prediction_is_skipped():
    tracker = FaceTracker()
    follow(tracker, [0.2] * 5)

    tracked = tracker.update(face_at(0.2 + 2 * FaceTracker.GATE_M), 5 * FRAME_PERIOD_S)

    assert tracked.position.y_m == pytest.approx(0.2)


def test_a_face_far_from_the_prediction_twice_in_a_row_starts_over_there():
    tracker = FaceTracker()
    follow(tracker, [0.2] * 5)
    far_m = 0.2 + 2 * FaceTracker.GATE_M

    tracked = follow(tracker, [far_m, far_m], start_s=5 * FRAME_PERIOD_S)

    assert tracked.position == face_at(far_m)
    assert tracked.velocity_m_s == (0.0, 0.0, 0.0)


def test_a_forgotten_face_starts_over():
    tracker = FaceTracker()
    follow(tracker, [0.04 * i for i in range(10)])

    tracker.forget()
    tracked = tracker.update(face_at(-0.5), 10.0)

    assert tracked.position == face_at(-0.5)
    assert tracked.velocity_m_s == (0.0, 0.0, 0.0)


def test_without_a_face_it_predicts_nothing():
    assert FaceTracker().predicted_at(1.0) is None


def test_it_predicts_where_the_face_will_be_from_its_speed():
    tracker = FaceTracker()
    tracker.update(Face3D(1.0, 0.0, 0.0), at=0.0)
    tracker.update(Face3D(1.0, 0.1, 0.0), at=0.2)

    assert tracker.predicted_at(0.4).y_m > tracker.predicted_at(0.2).y_m  # still moving left
