"""Unit tests for FaceGlanceReflex: one glance per face that appears, then letting go."""

import logging
import math

import numpy as np
import pytest

from reachy_alive.brain.brainstem.reflexes.face_glance_reflex import FaceGlanceReflex
from reachy_alive.brain.sensory_cortex.vision.vision_features import SeenFace
from reachy_alive.shared_state import CommandedPose, SharedState

FACE_ON_THE_LEFT = SeenFace(x=-0.5, y=0.0, distance_m=1.0, yaw_rad=math.radians(15), pitch_rad=0.0)


FACE_ON_THE_LEFT_AND_BELOW = SeenFace(
    x=-0.5, y=0.4, distance_m=1.0, yaw_rad=math.radians(15), pitch_rad=math.radians(10)
)


def head_turned_by(yaw_rad):
    """A head pose turned around the vertical axis, as the MotionGenerator sends it."""
    cos, sin = math.cos(yaw_rad), math.sin(yaw_rad)
    return np.array([[cos, -sin, 0, 0], [sin, cos, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])


def head_tilted_by(pitch_rad):
    """A head pose tilted around the side axis, positive down, as the MotionGenerator sends it."""
    cos, sin = math.cos(pitch_rad), math.sin(pitch_rad)
    return np.array([[cos, 0, sin, 0], [0, 1, 0, 0], [-sin, 0, cos, 0], [0, 0, 0, 1]])


@pytest.fixture
def state():
    return SharedState()


def test_without_a_face_it_proposes_nothing(state):
    assert FaceGlanceReflex(state).propose(now=1.0) is None


def test_it_looks_at_a_face_that_appears(state):
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)

    proposal = FaceGlanceReflex(state).propose(now=1.1)

    assert proposal.move_to_start is None
    assert proposal.look_at.yaw_rad == pytest.approx(math.radians(15))


def test_it_looks_once_while_the_face_stays(state):
    reflex = FaceGlanceReflex(state)
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)

    reflex.propose(now=1.1)

    assert reflex.propose(now=1.2) is None


def test_it_looks_again_at_a_face_that_comes_back(state):
    reflex = FaceGlanceReflex(state)
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)
    reflex.propose(now=1.1)
    state.vision.record_face_lost(2.0)
    reflex.propose(now=1.0 + FaceGlanceReflex.HOLD_S)  # lets go
    state.vision.record_face_appeared(6.0, FACE_ON_THE_LEFT)

    proposal = reflex.propose(now=6.1)

    assert proposal.look_at.yaw_rad == pytest.approx(math.radians(15))


def test_the_angle_adds_to_where_the_head_already_points(state):
    state.record_commanded_pose(
        CommandedPose(at=0.9, head=head_turned_by(math.radians(30)), antennas=np.zeros(2))
    )
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)

    proposal = FaceGlanceReflex(state).propose(now=1.1)

    assert proposal.look_at.yaw_rad == pytest.approx(math.radians(45))


def test_it_looks_down_at_a_face_below_the_center(state):
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT_AND_BELOW)

    proposal = FaceGlanceReflex(state).propose(now=1.1)

    assert proposal.look_at.pitch_rad == pytest.approx(math.radians(10))


def test_the_pitch_adds_to_where_the_head_already_points(state):
    head = head_turned_by(math.radians(30)) @ head_tilted_by(math.radians(-20))  # up and left
    state.record_commanded_pose(CommandedPose(at=0.9, head=head, antennas=np.zeros(2)))
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT_AND_BELOW)

    proposal = FaceGlanceReflex(state).propose(now=1.1)

    assert proposal.look_at.yaw_rad == pytest.approx(math.radians(45))
    assert proposal.look_at.pitch_rad == pytest.approx(math.radians(-10))


def test_the_log_says_left_or_right_and_up_or_down(state, caplog):
    head = head_turned_by(math.radians(30)) @ head_tilted_by(math.radians(-20))  # up and left
    state.record_commanded_pose(CommandedPose(at=0.9, head=head, antennas=np.zeros(2)))
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT_AND_BELOW)

    with caplog.at_level(logging.INFO):
        FaceGlanceReflex(state).propose(now=1.1)

    assert "looking 45° left, 10° up" in caplog.text


# Letting go


def sent_with_body_at(state, body_yaw_rad):
    """Record a last pose sent with the body turned by body_yaw_rad, head over it."""
    state.record_commanded_pose(
        CommandedPose(
            at=0.9, head=head_turned_by(body_yaw_rad), antennas=np.zeros(2), body_yaw=body_yaw_rad
        )
    )


def looking_at_a_face(state):
    """A reflex that has just looked at a face that appeared at 1.0 s."""
    reflex = FaceGlanceReflex(state)
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)
    reflex.propose(now=1.1)
    return reflex


def test_it_keeps_looking_while_interest_lasts(state):
    reflex = looking_at_a_face(state)

    assert reflex.propose(now=1.0 + FaceGlanceReflex.HOLD_S - 0.1) is None


def test_once_interest_fades_the_head_comes_back_over_the_body(state):
    reflex = looking_at_a_face(state)
    sent_with_body_at(state, math.radians(10))

    proposal = reflex.propose(now=1.0 + FaceGlanceReflex.HOLD_S)

    assert proposal.look_at.yaw_rad == pytest.approx(math.radians(10))
    assert proposal.look_at.pitch_rad == 0.0  # level again


# A lost face


def test_a_lost_face_does_not_end_the_glance(state):
    reflex = looking_at_a_face(state)
    state.vision.record_face_lost(1.5)

    assert reflex.propose(now=1.6) is None


def test_a_lost_face_with_nobody_speaking_lets_go_once_interest_faded(state):
    reflex = looking_at_a_face(state)
    state.vision.record_face_lost(1.5)
    reflex.propose(now=1.6)

    assert reflex.propose(now=1.0 + FaceGlanceReflex.HOLD_S) is not None


def test_it_keeps_looking_where_a_lost_face_was_while_someone_speaks(state):
    reflex = looking_at_a_face(state)
    state.hearing.record_speaking_since(1.2)
    state.vision.record_face_lost(1.5)

    assert reflex.propose(now=1.0 + 2 * FaceGlanceReflex.HOLD_S) is None


def test_a_face_that_comes_back_while_it_looks_is_looked_at(state):
    reflex = looking_at_a_face(state)
    state.vision.record_face_lost(1.5)
    reflex.propose(now=1.6)
    state.vision.record_face_appeared(2.5, FACE_ON_THE_LEFT)

    proposal = reflex.propose(now=2.6)

    assert proposal.look_at.yaw_rad == pytest.approx(math.radians(15))


def test_a_face_that_comes_back_is_a_new_sign_of_interest(state):
    reflex = looking_at_a_face(state)
    state.vision.record_face_lost(1.5)
    state.vision.record_face_appeared(2.5, FACE_ON_THE_LEFT)
    reflex.propose(now=2.6)

    assert reflex.propose(now=1.0 + FaceGlanceReflex.HOLD_S) is None  # not since 1.0
    assert reflex.propose(now=2.5 + FaceGlanceReflex.HOLD_S) is not None


def test_after_letting_go_it_does_not_look_again_at_the_same_face(state):
    reflex = looking_at_a_face(state)
    reflex.propose(now=1.0 + FaceGlanceReflex.HOLD_S)  # lets go; the face stays

    assert reflex.propose(now=1.0 + FaceGlanceReflex.HOLD_S + 0.1) is None


# Speech keeps the interest


def test_it_keeps_looking_while_someone_speaks(state):
    reflex = looking_at_a_face(state)
    state.hearing.record_speaking_since(2.0)

    assert reflex.propose(now=1.0 + FaceGlanceReflex.HOLD_S + 5.0) is None


def test_it_lets_go_hold_s_after_the_speech_ends(state):
    reflex = looking_at_a_face(state)
    state.hearing.record_speaking_since(2.0)
    state.hearing.record_speech_ended(3.0)

    assert reflex.propose(now=3.0 + FaceGlanceReflex.HOLD_S - 0.1) is None
    assert reflex.propose(now=3.0 + FaceGlanceReflex.HOLD_S) is not None


def test_speech_that_ended_before_the_face_appeared_does_not_count(state):
    state.hearing.record_speech_ended(0.5)
    reflex = looking_at_a_face(state)

    assert reflex.propose(now=0.5 + FaceGlanceReflex.HOLD_S + 0.1) is None  # counts from 1.0
    assert reflex.propose(now=1.0 + FaceGlanceReflex.HOLD_S) is not None
