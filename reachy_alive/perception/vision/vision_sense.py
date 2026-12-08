"""The vision sense: the faces the camera sees, a few times a second."""

import time
from dataclasses import replace

import numpy as np
from reachy_mini import ReachyMini

from reachy_alive.frames import camera_to_image, world_to_camera
from reachy_alive.perception.sense import Sense
from reachy_alive.perception.vision.face_finder import (
    FaceFinder,
    ScoredFace,
)
from reachy_alive.perception.vision.face_presence_detector import FacePresenceDetector
from reachy_alive.perception.vision.vision_measurements import (
    CameraInfo,
    FaceDetection,
    VisionMeasurements,
)
from reachy_alive.state.robot_state import RobotState
from reachy_alive.state.settings import Settings
from reachy_alive.state.vision_facts import VisionFacts


class VisionSense(Sense):
    """Looks through the camera and describes each image by its VisionMeasurements."""

    NAME = "vision"
    # Looking for a face: the whole image, 5 times a second.
    PERIOD_S = 0.2
    # Tracking a face in view: a crop around it, asked 15 times a second. The
    # face-tracking spike's values: about 9 images a second on the robot, for
    # the same CPU (21 ms a crop against 40 ms the whole image).
    TRACKING_PERIOD_S = 0.067
    CROP_FACE_WIDTHS = 2.5
    MIN_CROP_SIDE_PX = 48
    # The crop is shrunk to about this width before the face finder.
    CROP_PX = 112
    # Wide enough to find a face up to about 2.5 m; each doubling costs about
    # twice the time to find faces.
    ANALYSED_WIDTH_PX = 320
    # Below this, what the face finder reports is noise, not a face it saw.
    MIN_FACE_SCORE = 0.3
    # How long before it arrives the camera took an image. Tuned on the robot
    # in the face-tracking spike: 0.05, 0.1 and 0.15 s tried.
    IMAGE_AGE_S = 0.05

    def __init__(
        self,
        reachy_mini: ReachyMini,
        settings: Settings,
        robot: RobotState,
        vision: VisionFacts,
        face_finder: FaceFinder | None = None,
    ) -> None:
        """Set up the face finder.

        Args:
            reachy_mini: Connected robot instance, only read.
            settings: Where the sense learns whether the page switched it off.
            robot: Read only: where the head was, to place the crop.
            vision: Read only: where the face in view is tracked, to crop around it.
            face_finder: Finds the faces in one image: the SDK's YuNet model,
                keeping each face's score, by default; a stand-in in tests.
                Not one of our detectors: it has no memory, no threshold of
                ours, and records no fact.
        """
        super().__init__(reachy_mini, settings)
        self._robot = robot
        self._vision = vision
        self._face_finder = face_finder or FaceFinder(score_threshold=self.MIN_FACE_SCORE)

    def period_s(self) -> float:
        """Return TRACKING_PERIOD_S while a face is in view, PERIOD_S otherwise."""
        if self._vision.snapshot().is_face_in_view:
            return self.TRACKING_PERIOD_S
        return self.PERIOD_S

    def is_available(self) -> bool:
        """Return whether the robot has a camera to look through."""
        return self._reachy_mini.media.camera is not None

    def _measure(self, perceived_at: float) -> VisionMeasurements | None:
        """Describe the faces in the latest image, dated when the camera took it.

        Step 1 - Acquire: the image, when the camera took it, and its lens.
        Step 2 - Process (Shrinking): one pixel in `step` each way, ANALYSED_WIDTH_PX wide.
        Step 3 - Detect: in a crop around the face in view, else in the whole
            image; the region searched is the region of interest.
        Step 4 - Describe: each face as a FaceDetection, nearest first.
        """
        # Step 1 - Acquire
        image = self._reachy_mini.media.get_frame()
        taken_at = time.monotonic() - self.IMAGE_AGE_S
        camera_matrix = self._reachy_mini.media.camera.K
        if image is None or camera_matrix is None:
            return None

        # Step 2 - Process (Shrinking)
        full_width_px = image.shape[1]
        step = max(1, full_width_px // self.ANALYSED_WIDTH_PX)
        small_image = image[::step, ::step]
        height_px, width_px = small_image.shape[:2]
        camera = CameraInfo(
            width_px=width_px,
            height_px=height_px,
            focal_px=float(camera_matrix[0, 0]) * width_px / full_width_px,
        )

        # Step 3 - Detect
        in_crop = self._faces_in_crop(image, step, camera, taken_at)
        if in_crop is None:
            found = self._face_finder.detect(small_image)
            roi_image_px = (0.0, 0.0, float(width_px), float(height_px))
        else:
            found, roi_image_px = in_crop

        # Step 4 - Describe
        faces = [VisionSense.to_face_detection(face) for face in found]
        return VisionMeasurements(
            perceived_at=taken_at,
            camera=camera,
            roi_image_px=roi_image_px,
            faces=tuple(sorted(faces, key=lambda face: face.box_image_px[2], reverse=True)),
        )

    def _faces_in_crop(self, image, step: int, camera: CameraInfo, taken_at: float):
        """Return the faces in a crop around the face in view, and the crop; None if none.

        Step 1 - Locate: where the face in view projects, with the head pose of the image.
        Step 2 - Cut: a square CROP_FACE_WIDTHS wide, shrunk to about CROP_PX.
        Step 3 - Detect: the faces in the crop; none, and the whole image is searched.
        Step 4 - Crop to image: the faces and the crop in the analysed image's pixels.
        """
        # Step 1 - Locate
        vision = self._vision.snapshot()
        robot = self._robot.snapshot()
        measured_pose = robot.measured_pose_at(taken_at)
        if not vision.is_face_in_view or measured_pose is None:
            return None
        face_camera_m = world_to_camera(
            vision.last_face_track.position_world_m, measured_pose.T_world_head
        )
        if face_camera_m[2] < 0.1:
            return None  # behind the camera
        x_px, y_px = camera_to_image(
            face_camera_m, camera.width_px, camera.height_px, camera.focal_px
        )

        # Step 2 - Cut
        face_width_m = FacePresenceDetector.AVERAGE_FACE_WIDTH_M
        face_width_px = camera.focal_px * face_width_m / face_camera_m[2]
        side_px = int(
            min(
                max(self.CROP_FACE_WIDTHS * face_width_px, self.MIN_CROP_SIDE_PX),
                camera.width_px,
                camera.height_px,
            )
        )
        left_px = int(np.clip(x_px - side_px / 2, 0, camera.width_px - side_px))
        top_px = int(np.clip(y_px - side_px / 2, 0, camera.height_px - side_px))
        # Cut from the camera's whole image, sharper than the analysed one.
        crop_step = max(1, (side_px * step) // self.CROP_PX)
        crop = np.ascontiguousarray(
            image[
                top_px * step : (top_px + side_px) * step : crop_step,
                left_px * step : (left_px + side_px) * step : crop_step,
            ]
        )

        # Step 3 - Detect
        found = self._face_finder.detect(crop)
        if not found:
            return None

        # Step 4 - Crop to image
        scale = crop_step / step  # crop pixels to analysed pixels

        def crop_to_image(point_px):
            return left_px + point_px[0] * scale, top_px + point_px[1] * scale

        faces = [
            replace(
                face,
                bbox=(*crop_to_image(face.bbox[:2]), face.bbox[2] * scale, face.bbox[3] * scale),
                nose=crop_to_image(face.nose),
                right_eye=crop_to_image(face.right_eye),
                left_eye=crop_to_image(face.left_eye),
            )
            for face in found
        ]
        roi_image_px = (float(left_px), float(top_px), float(side_px), float(side_px))
        return faces, roi_image_px

    @staticmethod
    def to_face_detection(face: ScoredFace) -> FaceDetection:
        """Describe a face found by the face finder."""
        return FaceDetection(
            box_image_px=tuple(float(value) for value in face.bbox),
            nose_image_px=(float(face.nose[0]), float(face.nose[1])),
            right_eye_image_px=(float(face.right_eye[0]), float(face.right_eye[1])),
            left_eye_image_px=(float(face.left_eye[0]), float(face.left_eye[1])),
            score=face.score,
        )
