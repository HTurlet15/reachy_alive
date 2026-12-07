"""Face presence: whether someone is in view, from the faces the vision sense sees."""

import logging

import numpy as np

from reachy_alive.frames import camera_to_world, image_to_camera
from reachy_alive.perception.detector import Detector
from reachy_alive.perception.vision.vision_measurements import Face2D, VisionMeasurements
from reachy_alive.state.robot_state import RobotState
from reachy_alive.state.vision_facts import Face3D, TrackedFace, VisionFacts

logger = logging.getLogger(__name__)


class FacePresenceDetector(Detector):
    """Decides when a face appears and leaves, despite the face detector's flickers.

    A face appears once seen without a break for APPEAR_AFTER_S, and leaves once
    unseen for DISAPPEAR_AFTER_S. The facts keep when it was really first and
    last seen: the delays only make the detector sure. A face counts as seen
    from FIND_SCORE; once in view, from KEEP_SCORE. Until a face is in view,
    it follows the nearest; then only that same face, the one within
    SAME_FACE_DEG of where it is tracked: another face is not it.
    """

    # Long enough to ignore a face imagined in a single image.
    APPEAR_AFTER_S = 0.4
    # Long enough to bridge the images where a far face is missed.
    DISAPPEAR_AFTER_S = 1.0
    # How sure the face finder must be to count a face as seen. A face in
    # view is kept down to KEEP_SCORE: half hidden or at the image's edge, its
    # score drops. Tuned on the robot.
    FIND_SCORE = 0.6
    KEEP_SCORE = 0.35
    # How far from where the face in view is tracked a face can be and still
    # be it. Tested on the robot: a phone held nearer no longer steals the gaze.
    SAME_FACE_DEG = 20.0
    # Farther faces are ignored. Provisional: to tune by eye on the robot.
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
        self._last_seen_at: float | None = None
        self._unseen_since: float | None = None
        self._filter.forget()
        self._facts.forget_face()

    def _detect(self, measurements: VisionMeasurements) -> None:
        """Follow the face through one image, and record what changed."""
        t = measurements.perceived_at
        min_score = self.KEEP_SCORE if self._in_view else self.FIND_SCORE
        # Nearest first: the sense sorts them.
        faces = [
            self.face_3d(face, measurements)
            for face in measurements.faces
            if face.score >= min_score
        ]
        faces = [face for face in faces if face.distance_m <= self.MAX_FACE_DISTANCE_M]
        tracked = self._filter.predicted_at(t) if self._in_view else None
        if tracked is not None:
            faces = [face for face in faces if face.angle_deg_to(tracked) <= self.SAME_FACE_DEG]
            faces.sort(key=lambda face: face.angle_deg_to(tracked))
        if not faces:
            self._follow_absence(t)
            return
        self._follow_face(t, faces[0])

    @classmethod
    def face_3d(cls, face: Face2D, measurements: VisionMeasurements) -> Face3D:
        """Return where a face seen in the image is, in the world frame."""
        camera = measurements.camera
        distance_m = camera.distance_of(face.width_px, cls.AVERAGE_FACE_WIDTH_M)
        nose_camera_m = image_to_camera(
            face.nose_x_px, face.nose_y_px, distance_m,
            camera.width_px, camera.height_px, camera.focal_px,
        )
        x_m, y_m, z_m = camera_to_world(nose_camera_m, measurements.measured_head_pose)
        return Face3D(x_m=float(x_m), y_m=float(y_m), z_m=float(z_m))

    def _while_robot_moves(self, measurements: VisionMeasurements) -> None:
        """Count absence, and a face not yet in view, again from scratch once the move is over.

        The robot's own move blurs or turns the camera: no evidence either way.
        A face seen too briefly to count yet must then be seen anew, without a
        break, and the filter starts over.
        """
        self._unseen_since = None
        self._filter.forget()
        if not self._in_view:
            self._first_seen_at = None

    def _follow_face(self, t: float, face: Face3D) -> None:
        """Note a face seen at `t`: it appears once seen long enough, then is followed."""
        if self._first_seen_at is None:
            self._first_seen_at = t
        self._last_seen_at = t
        self._unseen_since = None
        tracked = self._filter.update(face, t)
        seen_long_enough = t - self._first_seen_at >= self.APPEAR_AFTER_S
        if self._in_view:
            self._facts.record_main_face(tracked)
        elif seen_long_enough:
            self._in_view = True
            self._facts.record_face_appeared(self._first_seen_at, tracked)
            logger.info("Face appeared, %.1f m away", face.distance_m)

    def _follow_absence(self, t: float) -> None:
        """Note that no face is seen at `t`.

        A face seen too briefly to count yet is forgotten: it must be seen anew,
        without a break. A face in view leaves once unseen long enough.
        """
        if not self._in_view:
            self._first_seen_at = None  # a break: the face must be seen anew
            self._filter.forget()
            return
        if self._unseen_since is None:
            self._unseen_since = t
        unseen_long_enough = t - self._unseen_since >= self.DISAPPEAR_AFTER_S
        if unseen_long_enough:
            self._in_view = False
            self._first_seen_at = None
            self._unseen_since = None
            self._filter.forget()
            self._facts.record_face_lost(self._last_seen_at)
            logger.info("Face lost")


class FaceFilter:
    """An alpha-beta filter on the face's position in the world frame.

    Each image, it predicts where the face should be from its speed, then
    moves the position by ALPHA of the gap to the face seen, and the speed by
    BETA of it. A face seen farther than GATE_M from the prediction is
    skipped once; seen there again, the filter starts over from it.
    """

    # Provisional: chosen by simulation, to check on the robot.
    ALPHA = 0.5
    BETA = 0.4
    GATE_M = 0.3

    def __init__(self) -> None:
        """Start with no face."""
        self.forget()

    def forget(self) -> None:
        """Forget the face followed: the next one starts over."""
        self._tracked: TrackedFace | None = None
        self._skipped_last = False

    def predicted_at(self, at: float) -> Face3D | None:
        """Return where the face followed should be at `at`, or None if none is."""
        return None if self._tracked is None else self._tracked.position_at(at)

    def update(self, face: Face3D, at: float) -> TrackedFace:
        """Take in the face seen in the image grabbed at `at`, and return where it is tracked."""
        if self._tracked is None:
            return self._start(face, at)
        predicted = self._tracked.position_at(at)
        gap_m = np.array([
            face.x_m - predicted.x_m,
            face.y_m - predicted.y_m,
            face.z_m - predicted.z_m,
        ])
        if np.linalg.norm(gap_m) > self.GATE_M:
            return self._take_far_face(face, at)
        return self._correct(predicted, gap_m, at)

    def _start(self, face: Face3D, at: float) -> TrackedFace:
        """Start tracking from face, still."""
        self._tracked = TrackedFace(at=at, position=face, velocity_m_s=(0.0, 0.0, 0.0))
        self._skipped_last = False
        return self._tracked

    def _take_far_face(self, face: Face3D, at: float) -> TrackedFace:
        """Skip a face far from the prediction once; start over from it the second time."""
        if self._skipped_last:
            return self._start(face, at)
        self._skipped_last = True
        return self._tracked

    def _correct(self, predicted: Face3D, gap_m: np.ndarray, at: float) -> TrackedFace:
        """Move the prediction and the speed toward the face seen, by ALPHA and BETA."""
        dt_s = at - self._tracked.at
        x_m, y_m, z_m = np.array([predicted.x_m, predicted.y_m, predicted.z_m]) + self.ALPHA * gap_m
        velocity_m_s = np.array(self._tracked.velocity_m_s) + self.BETA / dt_s * gap_m
        self._tracked = TrackedFace(
            at=at,
            position=Face3D(x_m=float(x_m), y_m=float(y_m), z_m=float(z_m)),
            velocity_m_s=tuple(float(speed) for speed in velocity_m_s),
        )
        self._skipped_last = False
        return self._tracked
