"""A story test: someone comes, walks, is joined by a phone, and leaves.

The real parts, wired as main.py wires them, minus the robot: the face
presence detector reads images seen from where the head was sent, the
face-following reflex proposes, the ActionSelector chooses, the
MotionGenerator turns the head. Read top to bottom, it is the walkthrough
"Following a face" of ARCHITECTURE.md, run.
"""

import math
import queue

import numpy as np
import pytest

from reachy_alive.control.commands import CommandedPose, MeasuredPose
from reachy_alive.control.motion_generator import MotionGenerator
from reachy_alive.decision.action_selector import ActionSelector
from reachy_alive.decision.reflexes.face_following_reflex import (
    FaceAttention,
    FaceFollowingReflex,
    HeadAim,
)
from reachy_alive.decision.reflexes.reflex_manager import ReflexManager
from reachy_alive.frames import T_HEAD_CAMERA
from reachy_alive.perception.vision.face_presence_detector import FacePresenceDetector
from reachy_alive.perception.vision.vision_measurements import (
    CameraInfo,
    FaceDetection,
    VisionMeasurements,
)
from reachy_alive.state.state import State

TICK_S = 0.02
IMAGE_EVERY_TICKS = 10  # 5 images per second, as the vision sense
CAMERA = CameraInfo(width_px=320, height_px=180, focal_px=140.0)


def standing_at(yaw_deg: float, distance_m: float = 1.2) -> tuple[float, float, float]:
    """Where a person's nose is in the world: yaw_deg left of the robot's front, at head height."""
    yaw_rad = math.radians(yaw_deg)
    return (distance_m * math.cos(yaw_rad), distance_m * math.sin(yaw_rad), 0.0)


def seen_from(head_pose: np.ndarray, nose_world_m) -> FaceDetection | None:
    """How the camera sees a nose from this head pose, as the face finder reports it.

    None if the nose is behind the camera.
    """
    T_camera_world = np.linalg.inv(head_pose @ T_HEAD_CAMERA)
    x_m, y_m, z_m = (T_camera_world @ np.append(nose_world_m, 1.0))[:3]
    if z_m <= 0.0:
        return None
    nose_x_px = CAMERA.focal_px * x_m / z_m + CAMERA.width_px / 2
    nose_y_px = CAMERA.focal_px * y_m / z_m + CAMERA.height_px / 2
    width_px = CAMERA.focal_px * FacePresenceDetector.AVERAGE_FACE_WIDTH_M / z_m
    return FaceDetection(
        box_image_px=(nose_x_px - width_px / 2, nose_y_px - width_px / 2, width_px, width_px),
        nose_image_px=(nose_x_px, nose_y_px),
        right_eye_image_px=(nose_x_px - width_px / 4, nose_y_px - width_px / 6),
        left_eye_image_px=(nose_x_px + width_px / 4, nose_y_px - width_px / 6),
        score=0.9,
    )


def yaw_deg_of(head_pose: np.ndarray) -> float:
    """Where a head pose looks, left of the robot's front, in degrees."""
    return math.degrees(math.atan2(head_pose[1, 0], head_pose[0, 0]))


class Robot:
    """The app's decision and control parts, and a camera that sees what the script says."""

    def __init__(self) -> None:
        self.state = State()
        self.detector = FacePresenceDetector(self.state.vision, self.state.robot)
        self.generator = MotionGenerator()
        self.selector = ActionSelector(
            ReflexManager([]),
            FaceFollowingReflex(),
            NoIdleMoves(),
            queue.Queue(),
            self.generator,
        )
        self.now = 0.0
        self.head_pose = np.eye(4)
        self._ticks = 0

    def live(self, duration_s: float, *noses_world_m) -> None:
        """Run the loop for duration_s, with these people in front of the robot."""
        end = self.now + duration_s
        while self.now < end - 1e-9:
            if self._ticks % IMAGE_EVERY_TICKS == 0:
                self._see(noses_world_m)
            snapshot = self.state.snapshot()  # as the RobotController takes it, once per tick
            command = self.generator.tick(self.now, self.selector.choose(snapshot, self.now))
            self.head_pose = command.T_world_head
            # The head is measured where it was sent: this story has no lag.
            self.state.robot.record_measured_pose(
                MeasuredPose(at=self.now, T_world_head=command.T_world_head)
            )
            self.state.robot.record_commanded_pose(
                CommandedPose(
                    at=self.now,
                    T_world_head=command.T_world_head,
                    antennas_rad=command.antennas_rad,
                    body_yaw_world_rad=command.body_yaw_world_rad,
                )
            )
            self._ticks += 1
            self.now = round(self.now + TICK_S, 6)

    def _see(self, noses_world_m) -> None:
        """Hand the detector one image, taken now: the robot measured the head where it was sent."""
        faces = [seen_from(self.head_pose, nose) for nose in noses_world_m]
        faces = [face for face in faces if face is not None]
        self.detector.update(
            VisionMeasurements(
                perceived_at=self.now,
                camera=CAMERA,
                roi_image_px=(0.0, 0.0, float(CAMERA.width_px), float(CAMERA.height_px)),
                faces=tuple(sorted(faces, key=lambda face: face.box_image_px[2], reverse=True)),
            )
        )

    def looks_at_deg(self) -> float:
        return yaw_deg_of(self.head_pose)


class NoIdleMoves:
    """No idle move in this story: only the face counts."""

    def propose(self, snapshot, idle_for_s):
        return None


def test_following_a_face_from_arrival_to_departure():
    robot = Robot()

    # Nobody: the robot breathes, looking ahead.
    robot.live(1.0)
    assert robot.looks_at_deg() == pytest.approx(0.0, abs=1.0)

    # Someone comes, 20° to the left: seen for 0.4 s, the face appears; the head turns in 1 s.
    person = standing_at(20.0)
    robot.live(2.0, person)
    assert robot.state.vision.snapshot().is_face_in_view
    assert robot.looks_at_deg() == pytest.approx(20.0, abs=2.0)

    # They walk to 10° right, in 1.6 s: the head follows.
    for yaw_deg in np.linspace(20.0, -10.0, 16):
        robot.live(0.1, standing_at(yaw_deg))
    robot.live(0.5, standing_at(-10.0))
    assert robot.looks_at_deg() == pytest.approx(-10.0, abs=HeadAim.FOLLOW_THRESHOLD_DEG + 1.0)

    # A phone shows a face, nearer, 30° away: it doesn't take the face_following.
    phone = standing_at(20.0, distance_m=0.5)
    robot.live(1.0, standing_at(-10.0), phone)
    assert robot.looks_at_deg() == pytest.approx(-10.0, abs=HeadAim.FOLLOW_THRESHOLD_DEG + 1.0)

    # They leave, well before FACE_INTEREST_MAX_S: the face is lost, held a
    # moment, then the head comes back over the body, in TURN_DURATION_S.
    back_within_s = (
        FacePresenceDetector.DISAPPEAR_AFTER_S
        + FaceAttention.HOLD_AFTER_FACE_LOST_S
        + HeadAim.TURN_DURATION_S
        + 0.2
    )
    appeared_at = robot.state.vision.snapshot().last_face_appeared_at
    interest_ends_at = appeared_at + FaceAttention.FACE_INTEREST_MAX_S
    assert robot.now + back_within_s < interest_ends_at  # the leaving lets go, not the cap
    robot.live(back_within_s)
    assert not robot.state.vision.snapshot().is_face_in_view
    body_yaw_deg = math.degrees(
        robot.state.robot.snapshot().last_commanded_pose.body_yaw_world_rad or 0.0
    )
    assert robot.looks_at_deg() == pytest.approx(body_yaw_deg, abs=1.0)
