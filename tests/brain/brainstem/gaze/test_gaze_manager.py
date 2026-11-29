"""Unit tests for GazeManager: one glance per face that appears, then letting go."""

import logging
import math

import numpy as np
import pytest

from reachy_alive.brain.brainstem.gaze.gaze_manager import GazeManager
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
    assert GazeManager(state).propose(now=1.0) is None


def test_it_looks_at_a_face_that_appears(state):
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)

    proposal = GazeManager(state).propose(now=1.1)

    assert proposal.move_to_start is None
    assert proposal.look_at.yaw_rad == pytest.approx(math.radians(15))


def test_it_looks_once_while_the_face_stays(state):
    gaze = GazeManager(state)
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)

    gaze.propose(now=1.1)

    assert gaze.propose(now=1.2) is None


def test_it_looks_again_at_a_face_that_comes_back(state):
    gaze = GazeManager(state)
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)
    gaze.propose(now=1.1)
    state.vision.record_face_lost(2.0)
    gaze.propose(now=1.0 + GazeManager.HOLD_S)  # lets go
    state.vision.record_face_appeared(6.0, FACE_ON_THE_LEFT)

    proposal = gaze.propose(now=6.1)

    assert proposal.look_at.yaw_rad == pytest.approx(math.radians(15))


def test_the_angle_adds_to_where_the_head_already_points(state):
    state.record_commanded_pose(
        CommandedPose(at=0.9, head=head_turned_by(math.radians(30)), antennas=np.zeros(2))
    )
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)

    proposal = GazeManager(state).propose(now=1.1)

    assert proposal.look_at.yaw_rad == pytest.approx(math.radians(45))


def test_it_looks_down_at_a_face_below_the_center(state):
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT_AND_BELOW)

    proposal = GazeManager(state).propose(now=1.1)

    assert proposal.look_at.pitch_rad == pytest.approx(math.radians(10))


def test_the_pitch_adds_to_where_the_head_already_points(state):
    head = head_turned_by(math.radians(30)) @ head_tilted_by(math.radians(-20))  # up and left
    state.record_commanded_pose(CommandedPose(at=0.9, head=head, antennas=np.zeros(2)))
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT_AND_BELOW)

    proposal = GazeManager(state).propose(now=1.1)

    assert proposal.look_at.yaw_rad == pytest.approx(math.radians(45))
    assert proposal.look_at.pitch_rad == pytest.approx(math.radians(-10))


def test_the_log_says_left_or_right_and_up_or_down(state, caplog):
    head = head_turned_by(math.radians(30)) @ head_tilted_by(math.radians(-20))  # up and left
    state.record_commanded_pose(CommandedPose(at=0.9, head=head, antennas=np.zeros(2)))
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT_AND_BELOW)

    with caplog.at_level(logging.INFO):
        GazeManager(state).propose(now=1.1)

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
    """A gaze that has just looked at a face that appeared at 1.0 s."""
    gaze = GazeManager(state)
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)
    gaze.propose(now=1.1)
    return gaze


def test_it_keeps_looking_while_interest_lasts(state):
    gaze = looking_at_a_face(state)

    assert gaze.propose(now=1.0 + GazeManager.HOLD_S - 0.1) is None


def test_once_interest_fades_the_head_comes_back_over_the_body(state):
    gaze = looking_at_a_face(state)
    sent_with_body_at(state, math.radians(10))

    proposal = gaze.propose(now=1.0 + GazeManager.HOLD_S)

    assert proposal.look_at.yaw_rad == pytest.approx(math.radians(10))
    assert proposal.look_at.pitch_rad == 0.0  # level again


# A lost face


def test_a_lost_face_does_not_end_the_glance(state):
    gaze = looking_at_a_face(state)
    state.vision.record_face_lost(1.5)

    assert gaze.propose(now=1.6) is None


def test_a_lost_face_with_nobody_speaking_lets_go_once_interest_faded(state):
    gaze = looking_at_a_face(state)
    state.vision.record_face_lost(1.5)
    gaze.propose(now=1.6)

    assert gaze.propose(now=1.0 + GazeManager.HOLD_S) is not None


def test_it_keeps_looking_where_a_lost_face_was_while_someone_speaks(state):
    gaze = looking_at_a_face(state)
    state.hearing.record_speaking_since(1.2)
    state.vision.record_face_lost(1.5)

    assert gaze.propose(now=1.0 + 2 * GazeManager.HOLD_S) is None


def test_a_face_that_comes_back_while_it_looks_is_looked_at(state):
    gaze = looking_at_a_face(state)
    state.vision.record_face_lost(1.5)
    gaze.propose(now=1.6)
    state.vision.record_face_appeared(2.5, FACE_ON_THE_LEFT)

    proposal = gaze.propose(now=2.6)

    assert proposal.look_at.yaw_rad == pytest.approx(math.radians(15))


def test_a_face_that_comes_back_is_a_new_sign_of_interest(state):
    gaze = looking_at_a_face(state)
    state.vision.record_face_lost(1.5)
    state.vision.record_face_appeared(2.5, FACE_ON_THE_LEFT)
    gaze.propose(now=2.6)

    assert gaze.propose(now=1.0 + GazeManager.HOLD_S) is None  # not since 1.0
    assert gaze.propose(now=2.5 + GazeManager.HOLD_S) is not None


def test_after_letting_go_it_does_not_look_again_at_the_same_face(state):
    gaze = looking_at_a_face(state)
    gaze.propose(now=1.0 + GazeManager.HOLD_S)  # lets go; the face stays

    assert gaze.propose(now=1.0 + GazeManager.HOLD_S + 0.1) is None


# Speech keeps the interest


def test_it_keeps_looking_while_someone_speaks(state):
    gaze = looking_at_a_face(state)
    state.hearing.record_speaking_since(2.0)

    assert gaze.propose(now=1.0 + GazeManager.HOLD_S + 5.0) is None


def test_it_lets_go_hold_s_after_the_speech_ends(state):
    gaze = looking_at_a_face(state)
    state.hearing.record_speaking_since(2.0)
    state.hearing.record_speech_ended(3.0)

    assert gaze.propose(now=3.0 + GazeManager.HOLD_S - 0.1) is None
    assert gaze.propose(now=3.0 + GazeManager.HOLD_S) is not None


def test_speech_that_ended_before_the_face_appeared_does_not_count(state):
    state.hearing.record_speech_ended(0.5)
    gaze = looking_at_a_face(state)

    assert gaze.propose(now=0.5 + GazeManager.HOLD_S + 0.1) is None  # counts from 1.0
    assert gaze.propose(now=1.0 + GazeManager.HOLD_S) is not None


# Attention


def test_nobody_holds_its_attention_before_a_face(state):
    assert not GazeManager(state).holds_attention(now=1.0)


def test_a_face_it_looks_at_holds_its_attention_while_interest_lasts(state):
    gaze = looking_at_a_face(state)

    assert gaze.holds_attention(now=1.0 + GazeManager.HOLD_S - 0.1)


def test_attention_is_released_once_interest_faded(state):
    gaze = looking_at_a_face(state)

    assert not gaze.holds_attention(now=1.0 + GazeManager.HOLD_S)


def test_asking_about_attention_changes_nothing(state):
    gaze = looking_at_a_face(state)
    gaze.holds_attention(now=1.0 + GazeManager.HOLD_S)  # interest faded, but it only asks

    assert gaze.propose(now=1.0 + GazeManager.HOLD_S) is not None  # still lets go
