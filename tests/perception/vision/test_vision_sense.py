"""Unit tests for the vision sense and its camera model: pixels, then whole images.

Pixel coordinates start at the image's top-left corner: x grows to the right,
y grows downward. The analysed image is 320x180, the size the sense shrinks
the camera's 1280x720 images to.
"""

import math
import time
from types import SimpleNamespace

import numpy as np
import pytest
from reachy_mini.vision.face_detector import Face, FaceDetector

from reachy_alive.control.commands import MeasuredPose
from reachy_alive.frames import camera_to_image, world_to_camera
from reachy_alive.perception.vision.face_finder import (
    FaceFinder,
    ScoredFace,
)
from reachy_alive.perception.vision.vision_measurements import CameraInfo, FaceDetection, ImageBox
from reachy_alive.perception.vision.vision_sense import VisionSense
from reachy_alive.state.state import State
from reachy_alive.state.vision_facts import FaceTrack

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


# The camera model: how far an object of known width is


def test_an_object_focal_times_its_width_wide_is_one_meter_away():
    assert math.isclose(CAMERA.distance_of(width_px=FOCAL_PX * 0.2, real_width_m=0.2), 1.0)


def test_an_object_half_as_wide_is_twice_as_far():
    near_m = CAMERA.distance_of(width_px=40, real_width_m=0.2)
    far_m = CAMERA.distance_of(width_px=20, real_width_m=0.2)

    assert math.isclose(far_m, 2 * near_m)


# One face, as the face finder found it


def face_box(
    left_px, top_px, width_px, nose=(0.0, 0.0), score=0.9, right_eye=(0.0, 0.0), left_eye=(0.0, 0.0)
) -> ScoredFace:
    """A square face box, as the face finder (YuNet) gives it."""
    return ScoredFace(
        bbox=(left_px, top_px, width_px, width_px),
        right_eye=right_eye,
        left_eye=left_eye,
        nose=nose,
        score=score,
    )


def test_a_face_is_described_by_its_box_eyes_nose_and_score():
    found = face_box(
        100, 50, 20, nose=(108, 62), score=0.7, right_eye=(104, 56), left_eye=(112, 56)
    )

    face = VisionSense.to_face_detection(found)

    assert face == FaceDetection(
        box=ImageBox(100, 50, 20, 20),
        nose_image_px=(108, 62),
        right_eye_image_px=(104, 56),
        left_eye_image_px=(112, 56),
        score=0.7,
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
    sense = VisionSense(reachy_mini, state.settings, state.robot, state.vision, face_finder)
    return sense, state, face_finder


def test_the_image_is_dated_when_the_camera_took_it_not_when_it_was_asked_for():
    sense, _, _ = make_sense()

    before = time.monotonic()
    measurements = sense.perceive(now=12.0)
    after = time.monotonic()

    # It arrived between before and after; the camera took it IMAGE_AGE_S earlier.
    assert before - VisionSense.IMAGE_AGE_S <= measurements.perceived_at
    assert measurements.perceived_at <= after - VisionSense.IMAGE_AGE_S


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

    assert [face.box.width_px for face in measurements.faces] == [40, 10]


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
    finder = FaceFinder.__new__(FaceFinder)
    for each in (sdk_finder, finder):
        each._score_threshold, each._nms_threshold = 0.6, 0.3

    sdk_faces = sdk_finder._decode(outputs, width=32)
    faces = finder._decode(outputs, width=32)

    as_sdk_faces = [
        Face(face.bbox, face.right_eye, face.left_eye, face.nose, face.score) for face in faces
    ]
    assert as_sdk_faces == sdk_faces
    assert [face.score for face in faces] == pytest.approx([0.9, 0.7])


# Tracking a face in view: faster, and on a crop around it


class CropFaceFinder:
    """Finds a face in the middle of each image it is shown, if `found`; remembers their shapes."""

    def __init__(self, found=True) -> None:
        self.found = found
        self.image_shapes = []

    def detect(self, image: np.ndarray) -> list[ScoredFace]:
        self.image_shapes.append(image.shape)
        if not self.found:
            return []
        height_px, width_px = image.shape[:2]
        x_px, y_px = width_px / 2, height_px / 2
        return [
            face_box(
                x_px - 10,
                y_px - 10,
                20,
                nose=(x_px, y_px),
                right_eye=(x_px - 5, y_px - 4),
                left_eye=(x_px + 5, y_px - 4),
            )
        ]


def tracking(found=True):
    """A vision sense with a face in view 1 m ahead, the head measured straight ahead."""
    sense, state, _ = make_sense()
    finder = CropFaceFinder(found)
    sense._face_finder = finder
    state.robot.record_measured_pose(MeasuredPose(at=time.monotonic(), T_world_head=np.eye(4)))
    track = FaceTrack(
        perceived_at=0.0, position_world_m=(1.0, 0.0, 0.0), velocity_world_m_s=(0.0, 0.0, 0.0)
    )
    state.vision.record_face_appeared(0.0, track)
    return sense, finder


def test_with_no_face_in_view_the_whole_image_is_searched_5_times_a_second():
    sense, _, _ = make_sense()
    finder = CropFaceFinder()
    sense._face_finder = finder

    sense.perceive(now=0.0)

    assert sense.period_s() == VisionSense.PERIOD_S
    assert finder.image_shapes == [(IMAGE_HEIGHT_PX, IMAGE_WIDTH_PX, 3)]


def test_a_face_in_view_is_looked_for_in_a_small_crop_15_times_a_second():
    sense, finder = tracking()

    sense.perceive(now=0.0)

    assert sense.period_s() == VisionSense.TRACKING_PERIOD_S
    crop_height_px, crop_width_px = finder.image_shapes[0][:2]
    assert crop_height_px == crop_width_px <= 2 * VisionSense.CROP_PX
    assert len(finder.image_shapes) == 1  # found in the crop: the whole image is not searched


def test_a_face_found_in_the_crop_is_placed_where_the_track_projects():
    sense, _ = tracking()
    expected_x_px, expected_y_px = camera_to_image(
        world_to_camera((1.0, 0.0, 0.0), np.eye(4)), IMAGE_WIDTH_PX, IMAGE_HEIGHT_PX, FOCAL_PX
    )

    nose_x_px, nose_y_px = sense.perceive(now=0.0).faces[0].nose_image_px

    assert nose_x_px == pytest.approx(expected_x_px, abs=1.0)
    assert nose_y_px == pytest.approx(expected_y_px, abs=1.0)


def test_a_crop_with_no_face_falls_back_to_the_whole_image():
    sense, finder = tracking(found=False)

    sense.perceive(now=0.0)

    assert len(finder.image_shapes) == 2
    assert finder.image_shapes[-1] == (IMAGE_HEIGHT_PX, IMAGE_WIDTH_PX, 3)


def test_the_whole_image_is_the_region_of_interest_with_no_face_in_view():
    sense, _, _ = make_sense()

    measurements = sense.perceive(now=0.0)

    assert measurements.roi == ImageBox(0.0, 0.0, IMAGE_WIDTH_PX, IMAGE_HEIGHT_PX)


def test_the_crop_is_the_region_of_interest_and_holds_the_face_found():
    sense, _ = tracking()

    measurements = sense.perceive(now=0.0)

    roi = measurements.roi
    assert roi.width_px == roi.height_px < IMAGE_HEIGHT_PX
    nose_x_px, nose_y_px = measurements.faces[0].nose_image_px
    assert roi.left_px < nose_x_px < roi.left_px + roi.width_px
    assert roi.top_px < nose_y_px < roi.top_px + roi.height_px


def test_the_eyes_found_in_the_crop_are_placed_back_beside_the_nose():
    sense, _ = tracking()

    face = sense.perceive(now=0.0).faces[0]

    nose_x_px, nose_y_px = face.nose_image_px
    right_x_px, right_y_px = face.right_eye_image_px
    left_x_px, _ = face.left_eye_image_px
    assert right_x_px < nose_x_px < left_x_px
    assert right_y_px < nose_y_px
    assert abs(left_x_px - right_x_px) < 20  # in the analysed image, not the crop's pixels
