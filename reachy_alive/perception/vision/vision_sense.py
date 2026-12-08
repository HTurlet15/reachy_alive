"""The vision sense: the faces the camera sees, a few times a second."""

import time

from reachy_mini import ReachyMini

from reachy_alive.perception.sense import Sense
from reachy_alive.perception.vision.face_finder import (
    FaceFinder,
    ScoredFace,
)
from reachy_alive.perception.vision.vision_measurements import (
    CameraInfo,
    FaceDetection,
    VisionMeasurements,
)
from reachy_alive.state.settings import Settings


class VisionSense(Sense):
    """Looks through the camera and describes each image by its VisionMeasurements."""

    NAME = "vision"
    PERIOD_S = 0.2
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
        face_finder: FaceFinder | None = None,
    ) -> None:
        """Set up the face finder.

        Args:
            reachy_mini: Connected robot instance, only read.
            settings: Where the sense learns whether the page switched it off.
            face_finder: Finds the faces in one image: the SDK's YuNet model,
                keeping each face's score, by default; a stand-in in tests.
                Not one of our detectors: it has no memory, no threshold of
                ours, and records no fact.
        """
        super().__init__(reachy_mini, settings)
        self._face_finder = face_finder or FaceFinder(score_threshold=self.MIN_FACE_SCORE)

    def is_available(self) -> bool:
        """Return whether the robot has a camera to look through."""
        return self._reachy_mini.media.camera is not None

    def _measure(self, perceived_at: float) -> VisionMeasurements | None:
        """Describe the faces in the latest image, dated when the camera took it."""
        image = self._reachy_mini.media.get_frame()
        taken_at = time.monotonic() - self.IMAGE_AGE_S
        camera_matrix = self._reachy_mini.media.camera.K
        if image is None or camera_matrix is None:
            return None
        full_width_px = image.shape[1]
        # Keeps one pixel in `step` each way: fast, and enough for faces.
        step = max(1, full_width_px // self.ANALYSED_WIDTH_PX)
        small_image = image[::step, ::step]
        height_px, width_px = small_image.shape[:2]
        camera = CameraInfo(
            width_px=width_px,
            height_px=height_px,
            focal_px=float(camera_matrix[0, 0]) * width_px / full_width_px,
        )
        found = self._face_finder.detect(small_image)
        faces = [VisionSense.to_face_detection(face) for face in found]
        return VisionMeasurements(
            perceived_at=taken_at,
            camera=camera,
            faces=tuple(sorted(faces, key=lambda face: face.width_image_px, reverse=True)),
        )

    @staticmethod
    def to_face_detection(face: ScoredFace) -> FaceDetection:
        """Describe a face found by the face finder."""
        _, _, width_px, _ = face.bbox
        nose_x_px, nose_y_px = face.nose
        return FaceDetection(
            nose_image_px=(float(nose_x_px), float(nose_y_px)),
            width_image_px=float(width_px),
            score=face.score,
        )
