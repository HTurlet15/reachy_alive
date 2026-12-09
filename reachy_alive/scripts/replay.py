"""Replay a recording through the vision detector, without the robot.

    uv run python -m reachy_alive.scripts.replay recordings/crouch-fast-1m.jsonl

Feeds each recorded image to a real FacePresenceDetector, with the robot's
state rebuilt from the recorded poses and moves, and writes, next to the
recording, a CSV with one row per image (<name>.csv), then prints a summary.
Open loop: the images are the ones the robot saw; a detector that would have
turned the head elsewhere cannot be judged here, only what it makes of them.
"""

import argparse
import csv
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from reachy_alive.control.commands import MeasuredPose
from reachy_alive.perception.vision.face_presence_detector import FacePresenceDetector
from reachy_alive.perception.vision.vision_measurements import (
    CameraInfo,
    FaceDetection,
    ImageBox,
    VisionMeasurements,
)
from reachy_alive.state.robot_state import RobotSnapshot
from reachy_alive.state.vision_facts import VisionFacts

# A face's box this close to the region searched's edge, in pixels, may be cut.
EDGE_PX = 1.0

COLUMNS = [
    "perceived_at",
    "roi_is_crop",
    "faces_found",
    "score",
    "touches_edge",
    "nose_x_px",
    "nose_y_px",
    "box_width_px",
    "is_face_in_view",
    "x_m",
    "y_m",
    "z_m",
    "vx_m_s",
    "vy_m_s",
    "vz_m_s",
]


@dataclass
class ReplayedRobot:
    """The robot's state as recorded, up to the line being replayed."""

    measured_poses: list[MeasuredPose] = field(default_factory=list)
    is_move_playing: bool = False
    last_move_ended_at: float | None = None

    def snapshot(self) -> RobotSnapshot:
        """Return the robot's state as the detector saw it then."""
        return RobotSnapshot(
            is_move_playing=self.is_move_playing,
            last_move_ended_at=self.last_move_ended_at,
            measured_poses=tuple(self.measured_poses[-RobotSnapshot.MEASURED_POSES_KEPT :]),
        )


def vision_measurements(line: dict) -> VisionMeasurements:
    """Rebuild one recorded image's measurements."""
    return VisionMeasurements(
        perceived_at=line["perceived_at"],
        camera=CameraInfo(**line["camera"]),
        roi=ImageBox(**line["roi"]),
        faces=tuple(
            FaceDetection(
                box=ImageBox(**face["box"]),
                nose_image_px=tuple(face["nose_image_px"]),
                right_eye_image_px=tuple(face["right_eye_image_px"]),
                left_eye_image_px=tuple(face["left_eye_image_px"]),
                score=face["score"],
            )
            for face in line["faces"]
        ),
    )


def touches_edge(box: ImageBox, roi: ImageBox) -> bool:
    """Return whether a face's box reaches the edge of the region searched."""
    return (
        box.left_px <= roi.left_px + EDGE_PX
        or box.top_px <= roi.top_px + EDGE_PX
        or box.left_px + box.width_px >= roi.left_px + roi.width_px - EDGE_PX
        or box.top_px + box.height_px >= roi.top_px + roi.height_px - EDGE_PX
    )


def replay(recording: Path) -> list[dict]:
    """Replay a recording, in the order its lines were recorded; return one row per image."""
    robot = ReplayedRobot()
    facts = VisionFacts()
    detector = FacePresenceDetector(facts, robot)
    rows = []
    for text in recording.read_text().splitlines():
        line = json.loads(text)
        kind = line["kind"]
        if kind == "measured_pose":
            T_world_head = np.array(line["T_world_head"])  # noqa: N806
            robot.measured_poses.append(MeasuredPose(at=line["at"], T_world_head=T_world_head))
        elif kind == "move":
            if robot.is_move_playing and not line["is_move_playing"]:
                robot.last_move_ended_at = line["at"]
            robot.is_move_playing = line["is_move_playing"]
        elif kind == "vision":
            measurements = vision_measurements(line)
            detector.update(measurements)
            rows.append(row_of(measurements, facts))
    return rows


def row_of(measurements: VisionMeasurements, facts: VisionFacts) -> dict:
    """Describe one image replayed: what was found in it, and what the detector made of it."""
    vision = facts.snapshot()
    nearest = measurements.faces[0] if measurements.faces else None
    track = vision.last_face_track
    whole = ImageBox.whole(measurements.camera)
    row = {
        "perceived_at": measurements.perceived_at,
        "roi_is_crop": measurements.roi != whole,
        "faces_found": len(measurements.faces),
        "score": nearest.score if nearest else None,
        "touches_edge": touches_edge(nearest.box, measurements.roi) if nearest else None,
        "nose_x_px": nearest.nose_image_px[0] if nearest else None,
        "nose_y_px": nearest.nose_image_px[1] if nearest else None,
        "box_width_px": nearest.box.width_px if nearest else None,
        "is_face_in_view": vision.is_face_in_view,
    }
    position = track.position_world_m if track else (None, None, None)
    velocity = track.velocity_world_m_s if track else (None, None, None)
    row.update(zip(("x_m", "y_m", "z_m"), position, strict=True))
    row.update(zip(("vx_m_s", "vy_m_s", "vz_m_s"), velocity, strict=True))
    return row


def summary(rows: list[dict]) -> str:
    """Return a few lines that say how the detector did."""
    in_view = [row["is_face_in_view"] for row in rows]
    losses = sum(
        1 for before, after in zip(in_view, in_view[1:], strict=False) if before and not after
    )
    vz = [row["vz_m_s"] for row in rows if row["is_face_in_view"] and row["vz_m_s"] is not None]
    found = sum(1 for row in rows if row["faces_found"])
    cut = sum(1 for row in rows if row["touches_edge"])
    lines = [
        f"images: {len(rows)}, with a face found: {found}, a face touching the edge: {cut}",
        f"images with a face in view: {sum(in_view)}, faces lost: {losses}",
    ]
    if vz:
        lines.append(f"vz while in view: {min(vz):.2f} to {max(vz):.2f} m/s")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    """Replay the recording named on the command line, write its CSV, print its summary."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("recording", type=Path, help="a recordings/<name>.jsonl file")
    arguments = parser.parse_args(argv)
    rows = replay(arguments.recording)
    csv_path = arguments.recording.with_suffix(".csv")
    with csv_path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(summary(rows))
    print(f"rows: {csv_path}")


if __name__ == "__main__":
    main(sys.argv[1:])
