"""Unit tests for the replay script: a recording fed back to the vision detector."""

import numpy as np

from reachy_alive.control.commands import MeasuredPose
from reachy_alive.perception.vision.vision_measurements import (
    AVERAGE_FACE_WIDTH_M,
    CameraInfo,
    FaceDetection,
    ImageBox,
    VisionMeasurements,
)
from reachy_alive.recorder import Recorder
from reachy_alive.scripts import replay

CAMERA = CameraInfo(width_px=320, height_px=180, focal_px=140.0)


def face_ahead(width_px=CAMERA.focal_px * AVERAGE_FACE_WIDTH_M, top_px=70.0) -> FaceDetection:
    """A face 1 m straight ahead; its box starts at top_px."""
    return FaceDetection(
        box=ImageBox(160.0 - width_px / 2, top_px, width_px, width_px),
        nose_image_px=(160.0, 90.0),
        right_eye_image_px=(153.0, 85.0),
        left_eye_image_px=(167.0, 85.0),
        score=0.9,
    )


def record_session(path, face_until_s: float, end_s: float, face=None) -> None:
    """Record a still head, and a face in each image until face_until_s."""
    recorder = Recorder(path)
    recorder.start()
    for tick in range(int(end_s / 0.02)):
        at = tick * 0.02
        recorder.record("measured_pose", MeasuredPose(at=at, T_world_head=np.eye(4)))
        if tick % 10 == 0:  # an image every 0.2 s
            faces = (face or face_ahead(),) if at < face_until_s else ()
            measurements = VisionMeasurements(
                perceived_at=at, camera=CAMERA, roi=ImageBox.whole(CAMERA), faces=faces
            )
            recorder.record("vision", measurements)
    recorder.stop()


def test_a_face_seen_then_gone_appears_and_is_lost_once(tmp_path):
    record_session(tmp_path / "session.jsonl", face_until_s=1.2, end_s=3.0)

    rows = replay.replay(tmp_path / "session.jsonl")

    assert len(rows) == 15
    assert any(row["is_face_in_view"] for row in rows)
    assert not rows[-1]["is_face_in_view"]
    assert "faces lost: 1" in replay.summary(rows)


def test_a_face_replayed_is_placed_where_it_was(tmp_path):
    record_session(tmp_path / "session.jsonl", face_until_s=3.0, end_s=1.0)

    rows = replay.replay(tmp_path / "session.jsonl")

    in_view = [row for row in rows if row["is_face_in_view"]]
    assert abs(in_view[-1]["x_m"] - 1.0) < 0.1  # 1 m ahead


def test_a_face_touching_the_top_of_the_image_is_counted(tmp_path):
    record_session(
        tmp_path / "session.jsonl", face_until_s=3.0, end_s=1.0, face=face_ahead(top_px=0.0)
    )

    rows = replay.replay(tmp_path / "session.jsonl")

    assert all(row["touches_edge"] for row in rows)


def test_the_script_writes_the_rows_next_to_the_recording(tmp_path, capsys):
    record_session(tmp_path / "session.jsonl", face_until_s=1.2, end_s=3.0)

    replay.main([str(tmp_path / "session.jsonl")])

    header = (tmp_path / "session.csv").read_text().splitlines()[0]
    assert header.startswith("perceived_at,roi_is_crop,faces_found")
    assert "faces lost: 1" in capsys.readouterr().out
