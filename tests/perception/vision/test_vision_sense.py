"""Unit tests for the vision sense and its camera model: pixels, then whole images.

Pixel coordinates start at the image's top-left corner: x grows to the right,
y grows downward. The analysed image is 320x180, the size the sense shrinks
the camera's 1280x720 images to.
"""

import math
from types import SimpleNamespace

import numpy as np
import pytest
from reachy_mini.vision.face_detector import Face, FaceDetector

from reachy_alive.control.commands import CommandedPose
from reachy_alive.perception.vision.scored_face_detector import (
    ScoredFace,
    ScoredFaceDetector,
)
from reachy_alive.perception.vision.vision_measurements import CameraInfo, Face2D
from reachy_alive.perception.vision.vision_sense import VisionSense
from reachy_alive.state.state import State

IMAGE_WIDTH_PX = 320
IMAGE_HEIGHT_PX = 180
CENTER_X_PX = IMAGE_WIDTH_PX / 2
CENTER_Y_PX = IMAGE_HEIGHT_PX / 2
FOCAL_PX = 140.0
CAMERA = CameraInfo(width_px=IMAGE_WIDTH_PX, height_px=IMAGE_HEIGHT_PX, focal_px=FOCAL_PX)

CAMERA_WIDTH_PX = 1280
CAMERA_HEIGHT_PX = 720
CAMERA_FOCAL_PX = 4 * FOCAL_PX  # shrunk 4 times, the focal length is FOCAL_PX
CAMERA_MATRIX = np.array([
    [CAMERA_FOCAL_PX, 0.0, CAMERA_WIDTH_PX / 2],
    [0.0, CAMERA_FOCAL_PX, CAMERA_HEIGHT_PX / 2],
    [0.0, 0.0, 1.0],
])
CAMERA_IMAGE = np.zeros((CAMERA_HEIGHT_PX, CAMERA_WIDTH_PX, 3), dtype=np.uint8)


# The camera model: from pixels to points in the camera frame


def test_the_center_of_the_image_is_straight_ahead_of_the_camera():
    point = CAMERA.point_at(CENTER_X_PX, CENTER_Y_PX, distance_m=2.0)

    assert point == pytest.approx([0.0, 0.0, 2.0])


def test_one_focal_length_right_of_the_center_is_as_far_right_as_ahead():
    point = CAMERA.point_at(CENTER_X_PX + FOCAL_PX, CENTER_Y_PX, distance_m=2.0)

    assert point == pytest.approx([2.0, 0.0, 2.0])  # the camera frame's x points right


def test_below_the_center_is_below_the_camera_s_axis():
    point = CAMERA.point_at(CENTER_X_PX, CENTER_Y_PX + FOCAL_PX, distance_m=2.0)

    assert point == pytest.approx([0.0, 2.0, 2.0])  # the camera frame's y points down


def test_an_object_focal_times_its_width_wide_is_one_meter_away():
    assert math.isclose(CAMERA.distance_of(width_px=FOCAL_PX * 0.2, real_width_m=0.2), 1.0)


def test_an_object_half_as_wide_is_twice_as_far():
    near_m = CAMERA.distance_of(width_px=40, real_width_m=0.2)
    far_m = CAMERA.distance_of(width_px=20, real_width_m=0.2)

    assert math.isclose(far_m, 2 * near_m)


# One face, as the face finder found it


def face_box(left_px, top_px, width_px, nose=(0.0, 0.0), score=0.9) -> ScoredFace:
    """A square face box, as the face finder (YuNet) gives it; the eyes don't matter."""
    return ScoredFace(
        bbox=(left_px, top_px, width_px, width_px),
        right_eye=(0.0, 0.0),
        left_eye=(0.0, 0.0),
        nose=nose,
        score=score,
    )


def test_a_face_is_described_by_its_box_center_its_nose_and_its_width():
    face = VisionSense.face_2d(face_box(100, 50, 20, nose=(108, 62), score=0.7))

    assert face == Face2D(
        center_x_px=110, center_y_px=60, nose_x_px=108, nose_y_px=62, width_px=20, score=0.7
    )


# Whole images, from a made-up camera and face detector


class FakeFaceFinder:
    """Finds the faces it is given, and remembers the size of the image it was shown."""

    def __init__(self, faces: list[ScoredFace]) -> None:
        self.faces = faces
        self.image_shape: tuple[int, ...] | None = None

    def detect(self, image: np.ndarray) -> list[ScoredFace]:
        self.image_shape = image.shape
        return self.faces


def make_sense(image=CAMERA_IMAGE, faces=(), has_camera=True, head_pose=None):
    """Build a vision sense on a made-up robot, its head measured at head_pose (straight ahead)."""
    camera = SimpleNamespace(K=CAMERA_MATRIX) if has_camera else None
    measured = np.eye(4) if head_pose is None else head_pose
    reachy_mini = SimpleNamespace(
        media=SimpleNamespace(camera=camera, get_frame=lambda: image),
        get_current_head_pose=lambda: measured,
    )
    state = State()
    face_finder = FakeFaceFinder(list(faces))
    return VisionSense(reachy_mini, state.robot, state.settings, face_finder), state, face_finder


def test_the_measurements_are_timed_by_the_reading():
    sense, _, _ = make_sense()

    measurements = sense.perceive(now=12.0)

    assert measurements.perceived_at == 12.0


def test_faces_are_found_in_a_shrunk_image():
    sense, _, face_finder = make_sense()

    sense.perceive(now=0.0)

    assert face_finder.image_shape == (IMAGE_HEIGHT_PX, IMAGE_WIDTH_PX, 3)


def test_the_camera_is_described_for_the_shrunk_image():
    sense, _, _ = make_sense()

    measurements = sense.perceive(now=0.0)

    assert measurements.camera == CAMERA  # the focal length shrinks with the image


def test_faces_come_widest_first_so_nearest_first():
    narrow = face_box(0, 0, width_px=10)
    wide = face_box(0, 0, width_px=40)
    sense, _, _ = make_sense(faces=[narrow, wide])

    measurements = sense.perceive(now=0.0)

    assert [face.width_px for face in measurements.faces] == [40, 10]


def test_the_measurements_carry_the_head_pose_measured_as_the_image_was_grabbed():
    measured = np.diag([1.0, 1.0, 1.0, 1.0])
    measured[0, 3] = 0.01
    sense, _, _ = make_sense(head_pose=measured)

    measurements = sense.perceive(now=0.0)

    assert measurements.measured_head_pose is measured


def test_the_pose_sent_does_not_count_only_the_measured_one():
    # While it moves, the head lags far behind the pose sent (vision README).
    sense, state, _ = make_sense()
    sent_head = np.eye(4)
    sent_head[0, 3] = 0.05
    state.robot.record_commanded_pose(CommandedPose(at=0.0, head=sent_head, antennas=np.zeros(2)))

    measurements = sense.perceive(now=0.0)

    assert np.array_equal(measurements.measured_head_pose, np.eye(4))


def test_the_measurements_say_when_the_robot_moves_itself():
    sense, state, _ = make_sense()
    state.robot.set_move_playing(True)

    measurements = sense.perceive(now=0.0)

    assert measurements.robot_moving_itself is True


def test_no_image_yet_gives_no_measurements():
    sense, _, _ = make_sense(image=None)

    assert sense.perceive(now=0.0) is None


def test_without_a_camera_the_sense_is_unavailable():
    sense, _, _ = make_sense(has_camera=False)

    assert sense.is_available() is False


# The face finder keeps each face's score


def yunet_outputs(scores_by_cell: dict[int, float]) -> dict[str, np.ndarray]:
    """YuNet's raw outputs for a 32 x 32 image: a face at each given cell of stride 8."""
    outputs = {}
    for stride in (8, 16, 32):
        cells = (32 // stride) ** 2
        score = np.zeros((1, cells, 1), dtype=np.float32)
        if stride == 8:
            for cell, cell_score in scores_by_cell.items():
                score[0, cell, 0] = cell_score
        outputs[f"cls_{stride}"] = score
        outputs[f"obj_{stride}"] = score
        outputs[f"bbox_{stride}"] = np.zeros((1, cells, 4), dtype=np.float32)
        outputs[f"kps_{stride}"] = np.zeros((1, cells, 10), dtype=np.float32)
    return outputs


def test_the_face_finder_finds_the_same_faces_as_the_sdk_with_their_score():
    # Two far apart faces, so none hides the other; cls = obj, so score = cls.
    outputs = yunet_outputs({0: 0.9, 15: 0.7})
    sdk_finder = FaceDetector.__new__(FaceDetector)
    finder = ScoredFaceDetector.__new__(ScoredFaceDetector)
    for each in (sdk_finder, finder):
        each._score_threshold, each._nms_threshold = 0.6, 0.3

    sdk_faces = sdk_finder._decode(outputs, width=32)
    faces = finder._decode(outputs, width=32)

    without_score = [Face(face.bbox, face.right_eye, face.left_eye, face.nose) for face in faces]
    assert without_score == sdk_faces
    assert [face.score for face in faces] == pytest.approx([0.9, 0.7])
