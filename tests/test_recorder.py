"""Unit tests for the Recorder: what the robot perceives and does, written to a file."""

import json

import numpy as np

from reachy_alive.control.commands import MeasuredPose
from reachy_alive.recorder import NullRecorder, Recorder, recorder_from_environment


def lines_of(path):
    return [json.loads(text) for text in path.read_text().splitlines()]


def test_each_event_is_one_line_with_its_kind_and_fields_in_order(tmp_path):
    recorder = Recorder(tmp_path / "session.jsonl")
    recorder.start()

    recorder.record("move", {"at": 1.0, "is_move_playing": True})
    recorder.record("measured_pose", MeasuredPose(at=2.0, T_world_head=np.eye(4)))
    recorder.stop()

    move, pose = lines_of(tmp_path / "session.jsonl")
    assert move == {"kind": "move", "at": 1.0, "is_move_playing": True}
    assert pose["kind"] == "measured_pose"
    assert pose["at"] == 2.0
    assert pose["T_world_head"] == np.eye(4).tolist()  # an array, written as lists


def test_stopping_writes_every_line_still_queued(tmp_path):
    recorder = Recorder(tmp_path / "session.jsonl")
    recorder.start()

    for tick in range(500):
        recorder.record("move", {"at": float(tick), "is_move_playing": False})
    recorder.stop()

    assert len(lines_of(tmp_path / "session.jsonl")) == 500


def test_recording_is_off_unless_the_variable_names_one():
    assert isinstance(recorder_from_environment({}), NullRecorder)
    assert isinstance(recorder_from_environment({"REACHY_ALIVE_RECORD": ""}), NullRecorder)


def test_the_variable_names_the_recording_file():
    recorder = recorder_from_environment({"REACHY_ALIVE_RECORD": "crouch-fast-1m"})

    assert recorder.path.name == "crouch-fast-1m.jsonl"
    assert recorder.path.parent.name == "recordings"


def test_the_null_recorder_records_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    recorder = NullRecorder()

    recorder.start()
    recorder.record("move", {"at": 1.0})
    recorder.stop()

    assert list(tmp_path.iterdir()) == []
