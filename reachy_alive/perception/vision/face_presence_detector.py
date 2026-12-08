"""Face presence: whether someone is in view, from the faces the vision sense sees."""

import logging

import numpy as np

from reachy_alive.frames import angle_between_rad, camera_to_world, image_to_camera
from reachy_alive.perception.detector import Detector
from reachy_alive.perception.vision.vision_measurements import FaceDetection, VisionMeasurements
from reachy_alive.state.robot_state import RobotSnapshot, RobotState
from reachy_alive.state.vision_facts import FaceTrack, VisionFacts

logger = logging.getLogger(__name__)


class FacePresenceDetector(Detector):
    """Decides when a face appears and leaves, despite the face detector's flickers.

    A face appears once seen without a break for APPEAR_AFTER_S, and leaves once
    unseen for DISAPPEAR_AFTER_S. The facts keep when it was really first and
    last seen: the delays only make the detector sure. A face counts as seen
    from START_SCORE; once in view, from END_SCORE. Until a face is in view,
    it tracks the nearest; then only that same face, the one within
    SAME_FACE_DEG of where it is tracked: another face is not it.
    """

    # Long enough to ignore a face imagined in a single image.
    APPEAR_AFTER_S = 0.4
    # Long enough to bridge the images where a far face is missed.
    DISAPPEAR_AFTER_S = 1.0
    # How sure the face finder must be to count a face as seen. A face in
    # view is kept down to END_SCORE: half hidden or at the image's edge, its
    # score drops. Tuned on the robot.
    START_SCORE = 0.6
    END_SCORE = 0.35
    # How far from where the face in view is tracked a face can be and still
    # be it. Tested on the robot: a phone held nearer no longer steals the attention.
    SAME_FACE_DEG = 20.0
    # Farther faces are ignored. Measured on the robot: beyond 2 m, the distance
    # read from the face's width is no longer reliable.
    MAX_FACE_DISTANCE_M = 2.0
    # As the face finder boxes it, ears and hair included. Measured with a tape,
    # 0.5 to 2.5 m. Faces vary by about 20 %, and so does the distance.
    AVERAGE_FACE_WIDTH_M = 0.195

    def __init__(self, facts: VisionFacts, robot: RobotState) -> None:
        """Start with no face in view."""
        super().__init__(facts, robot)
        self._filter = FaceFilter()
        self.forget()

    def forget(self) -> None:
        """Forget the face in view, without recording that it left: the robot stopped looking."""
        self._in_view = False
        self._first_seen_at: float | None = None
        self._unseen_started_at: float | None = None
        self._filter.forget()
        self._facts.record_face_out_of_view()

    def _detect(self, measurements: VisionMeasurements, robot: RobotSnapshot) -> None:
        """Track the face through one image, placed with the head pose of when it was taken."""
        perceived_at = measurements.perceived_at
        measured_pose = robot.measured_pose_at(perceived_at)
        # None near: the latest pose. None at all: before the first tick.
        if measured_pose is None and robot.measured_poses:
            measured_pose = robot.measured_poses[-1]
        if measured_pose is None:
            return
        min_score = self.END_SCORE if self._in_view else self.START_SCORE
        # Where each face's nose is in the world, nearest first: the sense sorts them.
        noses_world_m = [
            self.nose_world_m(face, measurements, measured_pose.T_world_head)
            for face in measurements.faces
            if face.score >= min_score
        ]
        noses_world_m = [
            nose for nose in noses_world_m if np.linalg.norm(nose) <= self.MAX_FACE_DISTANCE_M
        ]
        predicted_world_m = (
            self._filter.predicted_position_world_m_at(perceived_at) if self._in_view else None
        )
        if predicted_world_m is not None:
            noses_world_m = [
                nose
                for nose in noses_world_m
                if self._angle_deg(nose, predicted_world_m) <= self.SAME_FACE_DEG
            ]
            noses_world_m.sort(key=lambda nose: self._angle_deg(nose, predicted_world_m))
        if noses_world_m:
            self._on_face_seen(perceived_at, noses_world_m[0])
        else:
            self._on_no_face(perceived_at)
        self._facts.record_image_judged(perceived_at)

    @staticmethod
    def _angle_deg(nose_world_m, other_world_m) -> float:
        """Return the angle between two faces, seen from the neutral head, in degrees."""
        return float(np.degrees(angle_between_rad(nose_world_m, other_world_m)))

    @classmethod
    def nose_world_m(
        cls, face: FaceDetection, measurements: VisionMeasurements, T_world_head: np.ndarray  # noqa: N803
    ) -> tuple[float, float, float]:
        """Return where the nose of a face found in the image is, in the world frame."""
        camera = measurements.camera
        _, _, width_px, _ = face.box_image_px
        distance_m = camera.distance_of(width_px, cls.AVERAGE_FACE_WIDTH_M)
        nose_x_px, nose_y_px = face.nose_image_px
        nose_camera_m = image_to_camera(
            nose_x_px, nose_y_px, distance_m, camera.width_px, camera.height_px, camera.focal_px
        )
        nose_world_m = camera_to_world(nose_camera_m, T_world_head)
        return tuple(float(coordinate_m) for coordinate_m in nose_world_m)

    def _on_disturbed(self, measurements: VisionMeasurements, robot: RobotSnapshot) -> None:
        """Count absence, and a face not yet in view, again from scratch once the move is over.

        The robot's own move blurs or turns the camera: no evidence either way.
        A face seen too briefly to count yet must then be seen anew, without a
        break, and the filter starts over.
        """
        self._unseen_started_at = None
        self._filter.forget()
        if not self._in_view:
            self._first_seen_at = None

    def _on_face_seen(self, perceived_at: float, nose_world_m: tuple[float, float, float]) -> None:
        """Note a face seen at perceived_at: it appears once seen long enough, then is tracked."""
        if self._first_seen_at is None:
            self._first_seen_at = perceived_at
        self._unseen_started_at = None
        tracked = self._filter.update(nose_world_m, perceived_at)
        seen_long_enough = perceived_at - self._first_seen_at >= self.APPEAR_AFTER_S
        if self._in_view:
            self._facts.record_face_seen(tracked)
        elif seen_long_enough:
            self._in_view = True
            self._facts.record_face_appeared(self._first_seen_at, tracked)
            logger.info("Face appeared, %.1f m away", np.linalg.norm(nose_world_m))

    def _on_no_face(self, perceived_at: float) -> None:
        """Note that no face is seen at perceived_at.

        A face seen too briefly to count yet is forgotten: it must be seen anew,
        without a break. A face in view leaves once unseen long enough.
        """
        if not self._in_view:
            self._first_seen_at = None  # a break: the face must be seen anew
            self._filter.forget()
            return
        if self._unseen_started_at is None:
            self._unseen_started_at = perceived_at
        unseen_long_enough = perceived_at - self._unseen_started_at >= self.DISAPPEAR_AFTER_S
        if unseen_long_enough:
            self._in_view = False
            self._first_seen_at = None
            self._unseen_started_at = None
            self._filter.forget()
            self._facts.record_face_lost(perceived_at)
            logger.info("Face lost")


class FaceFilter:
    """An alpha-beta filter on the face's position in the world frame.

    Each image, it predicts where the face should be from its speed, then
    moves the position by ALPHA of the gap to the face seen, and the speed by
    BETA of it. A face seen farther than GATE_M from the prediction is
    skipped once; seen there again, the filter starts over from it.
    """

    # Chosen by simulation, then checked on the robot in the face-tracking spike.
    ALPHA = 0.5
    BETA = 0.4
    GATE_M = 0.3

    def __init__(self) -> None:
        """Start with no face."""
        self.forget()

    def forget(self) -> None:
        """Forget the face tracked: the next one starts over."""
        self._track: FaceTrack | None = None
        self._skipped_previous = False

    def predicted_position_world_m_at(self, at: float) -> tuple[float, float, float] | None:
        """Return where the face tracked should be at `at`, in the world frame, or None."""
        return None if self._track is None else self._track.position_world_m_at(at)

    def update(self, nose_world_m: tuple[float, float, float], perceived_at: float) -> FaceTrack:
        """Take in the face seen in the image taken at perceived_at, and return its track."""
        if self._track is None:
            return self._start(nose_world_m, perceived_at)
        predicted_world_m = np.array(self._track.position_world_m_at(perceived_at))
        residual_m = np.array(nose_world_m) - predicted_world_m
        if np.linalg.norm(residual_m) > self.GATE_M:
            return self._skip_or_restart(nose_world_m, perceived_at)
        return self._correct(predicted_world_m, residual_m, perceived_at)

    def _start(self, nose_world_m: tuple[float, float, float], perceived_at: float) -> FaceTrack:
        """Start tracking from the face seen, still."""
        self._track = FaceTrack(
            perceived_at=perceived_at,
            position_world_m=tuple(nose_world_m),
            velocity_world_m_s=(0.0, 0.0, 0.0),
        )
        self._skipped_previous = False
        return self._track

    def _skip_or_restart(
        self, nose_world_m: tuple[float, float, float], perceived_at: float
    ) -> FaceTrack:
        """Skip a face far from the prediction once; start over from it the second time."""
        if self._skipped_previous:
            return self._start(nose_world_m, perceived_at)
        self._skipped_previous = True
        return self._track

    def _correct(
        self, predicted_world_m: np.ndarray, residual_m: np.ndarray, perceived_at: float
    ) -> FaceTrack:
        """Move the prediction and the speed toward the face seen, by ALPHA and BETA."""
        dt_s = perceived_at - self._track.perceived_at
        position_world_m = predicted_world_m + self.ALPHA * residual_m
        velocity_world_m_s = (
            np.array(self._track.velocity_world_m_s) + self.BETA / dt_s * residual_m
        )
        self._track = FaceTrack(
            perceived_at=perceived_at,
            position_world_m=tuple(float(m) for m in position_world_m),
            velocity_world_m_s=tuple(float(m_s) for m_s in velocity_world_m_s),
        )
        self._skipped_previous = False
        return self._track
