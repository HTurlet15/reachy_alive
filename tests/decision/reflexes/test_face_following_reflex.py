"""Unit tests for FaceFollowingReflex: looking at a face, for as long as it holds attention."""

import logging
import math

import numpy as np
import pytest

from reachy_alive.control.commands import CommandedPose
from reachy_alive.decision.reflexes.face_following_reflex import (
    AttentionChange,
    FaceAttention,
    FaceFollowingReflex,
    HeadAim,
)
from reachy_alive.frames import direction_of
from reachy_alive.state.state import State
from reachy_alive.state.vision_facts import FaceTrack


def face_at(yaw_deg, pitch_deg=0.0, distance_m=1.0):
    """A still face, in this direction from the neutral head (pitch positive below)."""
    yaw_rad, pitch_rad = math.radians(yaw_deg), math.radians(pitch_deg)
    position_world_m = (
        distance_m * math.cos(pitch_rad) * math.cos(yaw_rad),
        distance_m * math.cos(pitch_rad) * math.sin(yaw_rad),
        -distance_m * math.sin(pitch_rad),
    )
    return FaceTrack(
        perceived_at=0.0, position_world_m=position_world_m, velocity_world_m_s=(0.0, 0.0, 0.0)
    )


FACE_ON_THE_LEFT = face_at(yaw_deg=15)
FACE_ON_THE_LEFT_AND_BELOW = face_at(yaw_deg=15, pitch_deg=10)


def head_turned_by(yaw_rad):
    """A head pose turned around the vertical axis, as the MotionGenerator sends it."""
    cos, sin = math.cos(yaw_rad), math.sin(yaw_rad)
    return np.array([[cos, -sin, 0, 0], [sin, cos, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])


@pytest.fixture
def state():
    return State()


def lose_face(state, at):
    """The detector is sure the face left at `at`."""
    state.vision.record_face_lost(at)


class Ticked:
    """The face-following reflex, ticked with a snapshot of ``state`` taken at each call.

    As the RobotController does: one snapshot per tick.
    """

    def __init__(self, state):
        self.state = state
        self.reflex = FaceFollowingReflex()

    def tick(self, now):
        return self.reflex.tick(self.state.snapshot(), now)

    def propose(self, now):
        return self.tick(now).proposal


def reflex_of(state):
    """The face-following reflex, reading the faces, speech and the robot's state from ``state``."""
    return Ticked(state)


def test_without_a_face_it_proposes_nothing(state):
    assert reflex_of(state).propose(now=1.0) is None


def test_it_looks_at_a_face_that_appears(state):
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)

    proposal = reflex_of(state).propose(now=1.1)

    assert proposal.move_to_start is None
    assert proposal.look_at.yaw_world_rad == pytest.approx(math.radians(15))


def test_it_looks_once_while_the_face_stays(state):
    face_following = reflex_of(state)
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)

    face_following.propose(now=1.1)

    assert face_following.propose(now=1.2) is None


def test_it_looks_again_at_a_face_that_comes_back(state):
    face_following = reflex_of(state)
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)
    face_following.propose(now=1.1)
    lose_face(state, at=2.0)
    face_following.propose(now=2.0 + FaceAttention.HOLD_AFTER_FACE_LOST_S)  # lets go
    state.vision.record_face_appeared(7.0, FACE_ON_THE_LEFT)

    proposal = face_following.propose(now=7.1)

    assert proposal.look_at.yaw_world_rad == pytest.approx(math.radians(15))


BELOW_FACE = math.radians(HeadAim.LOOK_BELOW_FACE_DEG)


def test_it_looks_a_little_below_a_level_face(state):
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)

    proposal = reflex_of(state).propose(now=1.1)

    assert proposal.look_at.pitch_world_rad == pytest.approx(BELOW_FACE)


def test_it_looks_down_at_a_face_below_the_center(state):
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT_AND_BELOW)

    proposal = reflex_of(state).propose(now=1.1)

    assert proposal.look_at.pitch_world_rad == pytest.approx(math.radians(10) + BELOW_FACE)


def test_the_log_says_where_it_looks_in_signed_degrees(state, caplog):
    face_up_and_right = face_at(yaw_deg=-45, pitch_deg=-20)
    state.vision.record_face_appeared(1.0, face_up_and_right)

    with caplog.at_level(logging.INFO):
        reflex_of(state).propose(now=1.1)

    assert "looking at yaw -45°, pitch -10°" in caplog.text


# Letting go


def sent_with_body_at(state, body_yaw_world_rad):
    """Record a last pose sent with the body turned by body_yaw_world_rad, head over it."""
    state.robot.record_commanded_pose(
        CommandedPose(
            at=0.9,
            T_world_head=head_turned_by(body_yaw_world_rad),
            antennas_rad=np.zeros(2),
            body_yaw_world_rad=body_yaw_world_rad,
        )
    )


def looking_at_a_face(state):
    """A face_following that has just looked at a face that appeared at 1.0 s."""
    face_following = reflex_of(state)
    state.vision.record_face_appeared(1.0, FACE_ON_THE_LEFT)
    face_following.propose(now=1.1)
    return face_following


SILENT_FACE_DONE_AT = 1.0 + FaceAttention.FACE_INTEREST_MAX_S


# A silent face in view


def test_it_keeps_looking_at_a_silent_face_in_view_for_face_interest_max_s(state):
    face_following = looking_at_a_face(state)

    assert face_following.propose(now=SILENT_FACE_DONE_AT - 0.1) is None
    assert face_following.propose(now=SILENT_FACE_DONE_AT) is not None


def test_once_interest_fades_the_head_comes_back_over_the_body(state):
    face_following = looking_at_a_face(state)
    sent_with_body_at(state, math.radians(10))

    proposal = face_following.propose(now=SILENT_FACE_DONE_AT)

    assert proposal.look_at.yaw_world_rad == pytest.approx(math.radians(10))
    assert proposal.look_at.pitch_world_rad == 0.0  # level again


def test_after_letting_go_it_does_not_look_again_at_the_same_silent_face(state):
    face_following = looking_at_a_face(state)
    face_following.propose(now=SILENT_FACE_DONE_AT)  # lets go; the face stays

    assert face_following.propose(now=SILENT_FACE_DONE_AT + 5.0) is None


# A lost face


def test_it_lets_go_as_soon_as_the_detector_is_sure_the_face_is_lost(state):
    face_following = looking_at_a_face(state)
    state.vision.record_face_lost(at=2.7)

    assert face_following.propose(now=2.7) is not None  # HOLD_AFTER_FACE_LOST_S is 0


def test_the_hold_counts_from_when_the_loss_was_confirmed_not_from_the_last_sighting(
    state, monkeypatch
):
    monkeypatch.setattr(FaceAttention, "HOLD_AFTER_FACE_LOST_S", 1.0)
    face_following = looking_at_a_face(state)
    state.vision.record_face_lost(at=2.7)

    assert face_following.propose(now=2.7) is None  # 1.2 s after the last sighting
    assert face_following.propose(now=3.6) is None
    assert face_following.propose(now=3.7) is not None  # 1 s after the loss was confirmed


def test_a_face_lost_late_still_lets_go_face_interest_max_s_after_it_appeared(state):
    face_following = looking_at_a_face(state)
    lose_face(state, at=SILENT_FACE_DONE_AT - 1.0)

    assert face_following.propose(now=SILENT_FACE_DONE_AT) is not None


def test_speech_does_not_hold_a_lost_face(state):
    face_following = looking_at_a_face(state)
    state.hearing.record_speech_started(1.2)
    lose_face(state, at=1.5)

    # it lets go
    assert face_following.propose(now=1.5 + FaceAttention.HOLD_AFTER_FACE_LOST_S) is not None


def test_a_face_that_comes_back_while_it_looks_is_looked_at(state):
    face_following = looking_at_a_face(state)
    lose_face(state, at=1.5)
    face_following.propose(now=1.6)
    state.vision.record_face_appeared(2.5, FACE_ON_THE_LEFT)

    proposal = face_following.propose(now=2.6)

    assert proposal.look_at.yaw_world_rad == pytest.approx(math.radians(15))


def test_a_face_that_comes_back_counts_from_its_new_appearance(state):
    face_following = looking_at_a_face(state)
    lose_face(state, at=1.5)
    state.vision.record_face_appeared(2.5, FACE_ON_THE_LEFT)
    face_following.propose(now=2.6)

    assert face_following.propose(now=SILENT_FACE_DONE_AT) is None  # not since 1.0
    assert face_following.propose(now=2.5 + FaceAttention.FACE_INTEREST_MAX_S) is not None


# Speech


def test_it_keeps_looking_while_someone_speaks(state):
    face_following = looking_at_a_face(state)
    state.hearing.record_speech_started(2.0)

    assert face_following.propose(now=SILENT_FACE_DONE_AT + 5.0) is None


def test_it_lets_go_face_interest_max_s_after_the_speech_ends(state):
    face_following = looking_at_a_face(state)
    state.hearing.record_speech_started(2.0)
    face_following.propose(now=12.0)  # still speaking: renews the interest
    state.hearing.record_speech_ended()

    assert face_following.propose(now=12.0 + FaceAttention.FACE_INTEREST_MAX_S - 0.1) is None
    assert face_following.propose(now=12.0 + FaceAttention.FACE_INTEREST_MAX_S) is not None


def test_someone_speaking_brings_the_attention_back_to_the_face_in_view(state):
    face_following = looking_at_a_face(state)
    face_following.propose(now=SILENT_FACE_DONE_AT)  # lets go; the face stays
    state.hearing.record_speech_started(SILENT_FACE_DONE_AT + 3.0)

    proposal = face_following.propose(now=SILENT_FACE_DONE_AT + 3.1)

    assert proposal.look_at.yaw_world_rad == pytest.approx(math.radians(15))


def test_after_speech_brought_it_back_it_lets_go_face_interest_max_s_later(state):
    face_following = looking_at_a_face(state)
    face_following.propose(now=SILENT_FACE_DONE_AT)  # lets go; the face stays
    state.hearing.record_speech_started(20.0)
    face_following.propose(now=20.1)  # looks back
    state.hearing.record_speech_ended()

    assert face_following.propose(now=20.1 + FaceAttention.FACE_INTEREST_MAX_S - 0.1) is None
    assert face_following.propose(now=20.1 + FaceAttention.FACE_INTEREST_MAX_S) is not None


def test_speech_without_a_face_in_view_brings_nothing_back(state):
    face_following = looking_at_a_face(state)
    lose_face(state, at=1.5)
    face_following.propose(now=1.5 + FaceAttention.HOLD_AFTER_FACE_LOST_S)  # lets go
    state.hearing.record_speech_started(10.0)

    assert face_following.propose(now=10.1) is None


# Following the face


def face_seen(state, at, yaw_deg):
    """Record the face in view in an image grabbed at `at`, 1 m away, level."""
    seen = face_at(yaw_deg)
    state.vision.record_face_seen(
        FaceTrack(
            perceived_at=at,
            position_world_m=seen.position_world_m,
            velocity_world_m_s=(0.0, 0.0, 0.0),
        )
    )


def test_it_does_not_follow_the_last_track_of_a_lost_face(state, monkeypatch):
    monkeypatch.setattr(FaceAttention, "HOLD_AFTER_FACE_LOST_S", 1.0)
    face_following = looking_at_a_face(state)
    face_seen(state, at=1.2, yaw_deg=40)  # moved, but lost before the next tick
    lose_face(state, at=1.3)

    assert face_following.propose(now=1.4) is None  # holding: no re-aim at where it was


def test_it_does_not_re_aim_at_a_face_that_stays_put(state):
    face_following = looking_at_a_face(state)
    face_seen(state, 1.2, yaw_deg=15.0)

    assert face_following.propose(now=1.3) is None


def test_it_does_not_re_aim_while_the_face_moves_less_than_the_threshold(state):
    face_following = looking_at_a_face(state)
    face_seen(state, 1.2, yaw_deg=15.0 + HeadAim.FOLLOW_THRESHOLD_DEG - 0.5)

    assert face_following.propose(now=1.3) is None


def test_it_re_aims_at_a_face_that_moved_more_than_the_threshold(state):
    face_following = looking_at_a_face(state)
    moved_yaw_deg = 15.0 + HeadAim.FOLLOW_THRESHOLD_DEG + 0.5
    face_seen(state, 1.2, yaw_deg=moved_yaw_deg)

    look_at = face_following.propose(now=1.3).look_at

    assert math.degrees(look_at.yaw_world_rad) == pytest.approx(moved_yaw_deg)
    assert look_at.duration_s == HeadAim.FOLLOW_DURATION_S


def test_the_threshold_counts_from_where_it_last_aimed(state):
    face_following = looking_at_a_face(state)
    step_deg = 0.75 * HeadAim.FOLLOW_THRESHOLD_DEG
    face_seen(state, 1.2, yaw_deg=15.0 + step_deg)
    face_following.propose(now=1.3)  # too small a move
    face_seen(state, 1.4, yaw_deg=15.0 + 2 * step_deg)

    assert face_following.propose(now=1.5) is not None  # two small moves add up


def test_it_no_longer_follows_once_it_let_go(state):
    face_following = looking_at_a_face(state)
    face_following.propose(now=SILENT_FACE_DONE_AT)  # lets go; the face stays
    face_seen(state, SILENT_FACE_DONE_AT + 1.0, yaw_deg=40.0)

    assert face_following.propose(now=SILENT_FACE_DONE_AT + 1.1) is None


# Attention


def test_it_is_not_running_before_a_face(state):
    assert not reflex_of(state).tick(now=1.0).is_running


def test_it_runs_while_the_face_keeps_its_interest(state):
    face_following = looking_at_a_face(state)

    assert face_following.tick(now=SILENT_FACE_DONE_AT - 0.1).is_running


def test_the_tick_that_lets_go_proposes_the_way_back_and_stops_running(state):
    face_following = looking_at_a_face(state)

    result = face_following.tick(now=SILENT_FACE_DONE_AT)

    assert result.proposal is not None  # back over the body
    assert not result.is_running


def test_it_has_been_idle_forever_before_a_face(state):
    assert reflex_of(state).tick(now=1.0).idle_for_s == math.inf


def test_it_is_never_idle_while_running(state):
    face_following = looking_at_a_face(state)

    assert face_following.tick(now=SILENT_FACE_DONE_AT - 0.1).idle_for_s == 0.0


def test_it_counts_idle_time_from_when_it_let_go(state):
    face_following = looking_at_a_face(state)
    face_following.tick(now=SILENT_FACE_DONE_AT)  # lets go

    assert face_following.tick(now=SILENT_FACE_DONE_AT + 3.0).idle_for_s == pytest.approx(3.0)


# Each part alone: FaceAttention says when, HeadAim says where


def test_attention_starts_once_for_a_face_that_appears_then_ends_once(state):
    attention = FaceAttention()
    state.vision.record_face_appeared(1.0, face_at(15.0))

    assert attention.update(state.snapshot(), now=1.1) is AttentionChange.STARTED
    assert attention.update(state.snapshot(), now=1.2) is None  # the same face: nothing changes

    lose_face(state, at=1.5)

    ended_at = 1.5 + FaceAttention.HOLD_AFTER_FACE_LOST_S
    assert attention.update(state.snapshot(), now=ended_at) is AttentionChange.ENDED
    assert attention.update(state.snapshot(), now=3.0) is None


def test_the_aim_moves_only_past_the_follow_threshold():
    aim = HeadAim()
    aim.start(face_at(15.0))

    assert aim.follow(face_at(15.0 + HeadAim.FOLLOW_THRESHOLD_DEG - 0.5), None, now=0.0) is None
    assert aim.follow(face_at(15.0 + HeadAim.FOLLOW_THRESHOLD_DEG + 0.5), None, now=0.0) is not None


# Coasting: a face unseen for a moment is looked for along its path


# An image taken after the face's last sighting, and without it.
IMAGE_WITHOUT_THE_FACE_AT = 1.2


def rising_face(up_m_s):
    """A face seen straight ahead, 1 m away, at 1.0 s, rising at up_m_s."""
    return FaceTrack(
        perceived_at=1.0, position_world_m=(1.0, 0.0, 0.0), velocity_world_m_s=(0.0, 0.0, up_m_s)
    )


def coasted_pitch_world_rad(last_face_track, unseen_s):
    """Return the pitch HeadAim looks at once the face is unseen_s along its path."""
    _, pitch_world_rad = direction_of(
        last_face_track.position_world_m_at(last_face_track.perceived_at + unseen_s)
    )
    return pitch_world_rad + BELOW_FACE


def test_face_following_coasts_a_face_that_rises_out_of_the_image(state):
    face_following = reflex_of(state)
    state.vision.record_face_appeared(1.0, rising_face(up_m_s=0.5))
    face_following.propose(now=1.0)  # turns toward it
    state.vision.record_image_judged(IMAGE_WITHOUT_THE_FACE_AT)

    look_at = face_following.propose(now=1.4).look_at  # unseen 0.4 s, still in view

    assert look_at.pitch_world_rad < BELOW_FACE  # it looks up, where the face went


def test_a_face_missing_from_one_image_is_aimed_where_it_was_seen():
    aim, last_face_track = HeadAim(), rising_face(up_m_s=1.0)
    aim.start(last_face_track)

    assert (
        aim.follow(last_face_track, IMAGE_WITHOUT_THE_FACE_AT, now=1.0 + HeadAim.COAST_AFTER_S)
        is None
    )


def test_a_face_still_in_the_last_image_is_not_coasted_while_it_is_being_found():
    aim, last_face_track = HeadAim(), rising_face(up_m_s=1.0)
    aim.start(last_face_track)

    # Older than COAST_AFTER_S, but only because the next image is not judged yet.
    assert aim.follow(last_face_track, last_face_track.perceived_at, now=1.4) is None


def test_a_face_unseen_longer_is_looked_for_along_its_path():
    aim, last_face_track = HeadAim(), rising_face(up_m_s=0.5)
    aim.start(last_face_track)

    look_at = aim.follow(last_face_track, IMAGE_WITHOUT_THE_FACE_AT, now=1.4)

    assert look_at.pitch_world_rad == pytest.approx(coasted_pitch_world_rad(last_face_track, 0.4))
    assert look_at.pitch_world_rad < BELOW_FACE  # it looks up, where the face went


def test_coasting_follows_the_path_for_coast_s_at_most():
    aim, last_face_track = HeadAim(), rising_face(up_m_s=0.5)
    aim.start(last_face_track)

    look_at = aim.follow(last_face_track, IMAGE_WITHOUT_THE_FACE_AT, now=3.0)  # unseen 2 s

    assert look_at.pitch_world_rad == pytest.approx(
        coasted_pitch_world_rad(last_face_track, HeadAim.COAST_S)
    )


def test_coasting_never_aims_farther_than_coast_max_deg_from_the_last_sighting():
    aim, last_face_track = HeadAim(), rising_face(up_m_s=5.0)
    aim.start(last_face_track)

    look_at = aim.follow(last_face_track, IMAGE_WITHOUT_THE_FACE_AT, now=1.0 + HeadAim.COAST_S)

    coasted_deg = math.degrees(BELOW_FACE - look_at.pitch_world_rad)
    assert coasted_deg == pytest.approx(HeadAim.COAST_MAX_DEG)


def test_letting_go_looks_back_over_the_body_level():
    look_at = HeadAim().back_over_body(body_yaw_world_rad=0.4)

    assert (look_at.yaw_world_rad, look_at.pitch_world_rad) == (0.4, 0.0)
    assert look_at.duration_s == HeadAim.TURN_DURATION_S
