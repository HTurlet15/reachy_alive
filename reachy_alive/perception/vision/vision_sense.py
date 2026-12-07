"""The vision sense: the faces the camera sees, a few times a second."""

from reachy_mini import ReachyMini

from reachy_alive.perception.sense import Sense
from reachy_alive.perception.vision.scored_face_detector import (
    ScoredFace,
    ScoredFaceDetector,
)
from reachy_alive.perception.vision.vision_measurements import (
    CameraInfo,
    Face2D,
    VisionMeasurements,
)
from reachy_alive.state.robot_state import RobotState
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

    def __init__(
        self,
        reachy_mini: ReachyMini,
        robot: RobotState,
        settings: Settings,
        face_finder: ScoredFaceDetector | None = None,
    ) -> None:
        """Set up the face finder.

        Args:
            reachy_mini: Connected robot instance, only read.
            robot: Where the sense learns whether the robot is moving itself.
            settings: Where the sense learns whether the page switched it off.
            face_finder: Finds the faces in one image: the SDK's YuNet model,
                keeping each face's score, by default; a stand-in in tests.
                Not one of our detectors: it has no memory, no threshold of
                ours, and records no fact.
        """
        super().__init__(reachy_mini, robot, settings)
        self._face_finder = face_finder or ScoredFaceDetector(score_threshold=self.MIN_FACE_SCORE)

    def is_available(self) -> bool:
        """Return whether the robot has a camera to look through."""
        return self._reachy_mini.media.camera is not None

    def _measure(
        self, perceived_at: float, robot_moving_itself: bool
    ) -> VisionMeasurements | None:
        """Describe the faces in the latest image, or return None if the camera isn't ready yet."""
        image = self._reachy_mini.media.get_frame()
        measured_head_pose = self._reachy_mini.get_current_head_pose()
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
        faces = [VisionSense.face_2d(face) for face in self._face_finder.detect(small_image)]
        return VisionMeasurements(
            perceived_at=perceived_at,
            camera=camera,
            measured_head_pose=measured_head_pose,
            faces=tuple(sorted(faces, key=lambda face: face.width_px, reverse=True)),
            robot_moving_itself=robot_moving_itself,
        )

    @staticmethod
    def face_2d(face: ScoredFace) -> Face2D:
        """Describe a face found by the face finder."""
        left_px, top_px, width_px, height_px = face.bbox
        nose_x_px, nose_y_px = face.nose
        return Face2D(
            center_x_px=left_px + width_px / 2,
            center_y_px=top_px + height_px / 2,
            nose_x_px=nose_x_px,
            nose_y_px=nose_y_px,
            width_px=width_px,
            score=face.score,
        )
