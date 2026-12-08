"""A snapshot never changes once handed out: neither by a later write nor by its reader."""

import dataclasses

import numpy as np
import pytest

from reachy_alive.control.commands import CommandedPose
from reachy_alive.state.state import State
from reachy_alive.state.vision_facts import FaceTrack

FACE = FaceTrack(perceived_at=1.0, position_world_m=(1.0, 0.0, 0.0), velocity_world_m_s=(0.0,) * 3)


def state_with_every_part_written():
    """A State where every part holds something, so that every field is checked."""
    state = State()
    state.vision.record_face_appeared(1.0, FACE)
    state.vision.record_face_lost(at=3.0, last_seen_at=2.0)
    state.hearing.record_sudden_noise(1.0)
    state.hearing.record_speech_started(2.0)
    state.touch.record_antenna_push_started("right", 1.0)
    state.inertial.record_bump(1.0)
    state.robot.set_move_playing(False)
    pose = CommandedPose(
        at=1.0, T_world_head=np.eye(4), antennas_rad=np.zeros(2), body_yaw_world_rad=0.1
    )
    state.robot.record_commanded_pose(pose)
    state.settings.set_sense_enabled("touch.right", False)
    return state


def assert_deeply_frozen(value, path="snapshot"):
    """Fail if anything reachable from value can be changed in place."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return
    if dataclasses.is_dataclass(value):
        for field in dataclasses.fields(value):
            with pytest.raises(dataclasses.FrozenInstanceError):
                setattr(value, field.name, None)
            assert_deeply_frozen(getattr(value, field.name), f"{path}.{field.name}")
        return
    if isinstance(value, np.ndarray):
        assert not value.flags.writeable, f"{path} is a writable array"
        return
    if isinstance(value, (tuple, frozenset)):
        for item in value:
            assert_deeply_frozen(item, path)
        return
    pytest.fail(f"{path} is a {type(value).__name__}, which can change in place")


def test_nothing_in_a_snapshot_can_be_changed_in_place():
    assert_deeply_frozen(state_with_every_part_written().snapshot())


def test_a_snapshot_does_not_change_when_the_state_is_written_afterwards():
    state = state_with_every_part_written()
    before = state.snapshot()

    state.vision.record_face_seen(FaceTrack(5.0, (2.0, 0.0, 0.0), (0.0,) * 3))
    state.hearing.record_speech_ended()
    state.touch.record_antenna_push_ended("right")
    state.inertial.record_bump(5.0)
    state.robot.set_move_playing(True)
    state.settings.set_idle_move_interval_range_s(1.0, 2.0)

    assert before.vision.last_face_track == FACE
    assert before.hearing.is_speaking
    assert before.touch.right.is_pushed
    assert before.inertial.last_bump_at == 1.0
    assert not before.robot.is_move_playing
    assert before.settings.idle_move_interval_range_s == (20.0, 30.0)


def test_one_write_changes_its_fields_together():
    state = State()
    state.vision.record_face_appeared(1.0, FACE)

    state.vision.record_face_lost(at=3.0, last_seen_at=2.0)

    vision = state.snapshot().vision
    assert not vision.is_face_in_view
    assert vision.last_face_loss_confirmed_at == 3.0


def test_recording_a_pose_leaves_the_sender_arrays_writable():
    head = np.eye(4)

    State().robot.record_commanded_pose(
        CommandedPose(at=1.0, T_world_head=head, antennas_rad=np.zeros(2))
    )

    head[0, 3] = 1.0  # the controller's own array is untouched


def test_an_unknown_antenna_side_is_refused():
    with pytest.raises(ValueError):
        State().snapshot().touch.antenna("middle")
