"""Unit tests for State and the senses' facts."""

import pytest

from reachy_alive.state.state import State
from reachy_alive.state.vision_facts import FaceTrack

FACE = FaceTrack(perceived_at=10.0, position_world_m=(1.0, 0.1, 0.2), velocity_world_m_s=(0, 0, 0))
FACE_MOVED = FaceTrack(
    perceived_at=10.2, position_world_m=(1.0, 0.5, 0.2), velocity_world_m_s=(0, 0, 0)
)


def test_no_bump_at_first():
    assert State().inertial.snapshot().last_bump_at is None


def test_record_bump_keeps_the_latest():
    inertial = State().inertial
    inertial.record_bump(10.0)
    inertial.record_bump(12.5)
    assert inertial.snapshot().last_bump_at == 12.5


def test_no_antenna_is_pushed_at_first():
    touch = State().touch
    assert not touch.snapshot().antenna("right").is_pushed
    assert not touch.snapshot().antenna("left").is_pushed
    assert touch.snapshot().antenna("left").last_push_started_at is None  # never pushed yet


def test_a_push_is_recorded_on_its_own_side():
    touch = State().touch
    touch.record_antenna_push_started("left", 3.0)
    assert touch.snapshot().antenna("left").is_pushed
    assert touch.snapshot().antenna("left").last_push_started_at == 3.0
    assert not touch.snapshot().antenna("right").is_pushed


def test_a_push_that_ended_keeps_when_it_started():
    touch = State().touch
    touch.record_antenna_push_started("left", 3.0)
    touch.record_antenna_push_ended("left")
    assert not touch.snapshot().antenna("left").is_pushed
    assert touch.snapshot().antenna("left").last_push_started_at == 3.0


def test_no_sudden_noise_at_first():
    assert State().hearing.snapshot().last_sudden_noise_at is None


def test_record_sudden_noise_keeps_the_latest():
    hearing = State().hearing
    hearing.record_sudden_noise(10.0)
    hearing.record_sudden_noise(12.5)
    assert hearing.snapshot().last_sudden_noise_at == 12.5


def test_no_face_at_first():
    vision = State().vision
    assert vision.snapshot().last_face_appeared_at is None
    assert not vision.snapshot().is_face_in_view
    assert vision.snapshot().last_face_seen_at is None
    assert vision.snapshot().last_face_track is None


def test_a_face_appears_with_its_position():
    vision = State().vision
    vision.record_face_appeared(at=10.0, face=FACE)
    assert vision.snapshot().last_face_appeared_at == 10.0
    assert vision.snapshot().is_face_in_view
    assert vision.snapshot().last_face_track == FACE


def test_the_face_moves_but_stays_seen_since_it_appeared():
    vision = State().vision
    vision.record_face_appeared(at=10.0, face=FACE)

    vision.record_face_seen(FACE_MOVED)

    assert vision.snapshot().last_face_appeared_at == 10.0
    assert vision.snapshot().last_face_track == FACE_MOVED
    assert vision.snapshot().last_face_seen_at == FACE_MOVED.perceived_at  # each sighting counts


def test_a_lost_face_keeps_its_last_track():
    vision = State().vision
    vision.record_face_appeared(at=10.0, face=FACE)

    vision.record_face_lost(at=16.0, last_seen_at=15.0)

    assert vision.snapshot().last_face_appeared_at == 10.0  # nothing is cleared: what last happened
    assert not vision.snapshot().is_face_in_view
    assert vision.snapshot().last_face_track == FACE
    assert vision.snapshot().last_face_seen_at == 15.0
    assert vision.snapshot().last_face_loss_confirmed_at == 16.0


def test_a_face_out_of_view_leaves_no_departure_behind():
    vision = State().vision
    vision.record_face_appeared(at=10.0, face=FACE)

    vision.record_face_out_of_view()

    assert vision.snapshot().last_face_appeared_at == 10.0
    assert not vision.snapshot().is_face_in_view
    assert vision.snapshot().last_face_track == FACE
    assert vision.snapshot().last_face_loss_confirmed_at is None


def test_a_face_s_distance_is_from_the_neutral_head():
    face = FaceTrack(
        perceived_at=0.0, position_world_m=(0.6, 0.0, 0.8), velocity_world_m_s=(0, 0, 0)
    )

    assert face.distance_m == pytest.approx(1.0)


def test_a_face_track_moves_on_at_its_speed():
    face = FaceTrack(
        perceived_at=1.0, position_world_m=(1.0, 0.0, 0.0), velocity_world_m_s=(0.0, 0.5, -0.1)
    )

    assert face.position_world_m_at(3.0) == pytest.approx((1.0, 1.0, -0.2))
