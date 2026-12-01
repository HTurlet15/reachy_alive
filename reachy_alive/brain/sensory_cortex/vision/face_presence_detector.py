"""Face presence: whether someone is in view, from the faces the vision sense sees."""

import logging
import math

import numpy as np

from reachy_alive.brain.sensory_cortex.detector import Detector
from reachy_alive.brain.sensory_cortex.frames import camera_to_world
from reachy_alive.brain.sensory_cortex.vision.face_tracker import FaceTracker
from reachy_alive.brain.sensory_cortex.vision.vision_facts import Face3D, VisionFacts
from reachy_alive.brain.sensory_cortex.vision.vision_features import Face2D, VisionFeatures
from reachy_alive.spike.tuning import T

logger = logging.getLogger(__name__)


class FacePresenceDetector(Detector):
    """Decides when a face appears and leaves, despite the face detector's flickers.

    A face appears once seen without a break for APPEAR_AFTER_S, and leaves once
    unseen for DISAPPEAR_AFTER_S. The facts keep when it was really first and
    last seen: the delays only make the detector sure.
    """

    # Long enough to ignore a face imagined in a single image.
    APPEAR_AFTER_S = 0.4
    # Long enough to bridge the images where a far face is missed.
    DISAPPEAR_AFTER_S = 1.0
    # Farther faces are ignored. Provisional: to tune by eye on the robot.
    MAX_FACE_DISTANCE_M = 2.0
    # As the face finder boxes it, ears and hair included. Measured with a tape,
    # 0.5 to 2.5 m. Faces vary by about 20 %, and so does the distance.
    AVERAGE_FACE_WIDTH_M = 0.195

    def __init__(self, facts: VisionFacts) -> None:
        """Start with no face in view."""
        super().__init__(facts)
        self._tracker = FaceTracker()
        self.forget()

    def forget(self) -> None:
        """Forget the face in view, without recording that it left: the robot stopped looking."""
        self._in_view = False
        self._first_seen_at: float | None = None
        self._last_seen_at: float | None = None
        self._unseen_since: float | None = None
        self._tracker.forget()
        self._facts.forget_face()

    def _detect(self, features: VisionFeatures) -> None:
        """Follow the nearest face through one image, and record what changed."""
        t = features.perceived_at
        if T("TWO_THRESHOLDS"):
            min_score = T("KEEP_SCORE") if self._in_view else T("FIND_SCORE")
        else:
            min_score = 0.6  # the SDK's default threshold
        candidates = [
            (face, self.face_3d(face, features))
            for face in features.faces  # widest first
            if face.score >= min_score
        ]
        candidates = [(f, p) for f, p in candidates if p.distance_m <= T("MAX_FACE_DISTANCE_M")]
        predicted = self._tracker.predicted_at(t) if self._in_view else None
        if T("SAME_FACE") and predicted is not None:
            near = [
                (f, p) for f, p in candidates
                if _angle_deg(p, predicted) <= T("SAME_FACE_DEG")
            ]
            candidates = sorted(near, key=lambda fp: _angle_deg(fp[1], predicted))
        self._log_image(features, candidates, min_score)
        if not candidates:
            self._follow_absence(t)
            return
        self._follow_face(t, candidates[0][1])

    def _log_image(self, features, candidates, min_score) -> None:
        """SPIKE: one line per image, for the logs we read together."""
        if not T("LOG_IMAGES"):
            return
        head = features.measured_head_pose
        head_yaw = math.degrees(math.atan2(head[1, 0], head[0, 0]))
        head_pitch = math.degrees(math.asin(max(-1.0, min(1.0, -head[2, 0]))))
        seen = " ".join(
            f"[nose=({f.nose_x_px:.0f},{f.nose_y_px:.0f}) w={f.width_px:.0f} s={f.score:.2f}]"
            for f in features.faces
        )
        chosen = ""
        if candidates:
            p = candidates[0][1]
            yaw = math.degrees(math.atan2(p.y_m, p.x_m))
            pitch = math.degrees(math.atan2(-p.z_m, math.hypot(p.x_m, p.y_m)))
            chosen = f"face=({yaw:+.1f}°,{pitch:+.1f}°,{p.distance_m:.2f}m)"
        logger.info(
            "DBG image t=%.3f head=(%+.1f°,%+.1f°) min=%.2f %s seen: %s",
            features.perceived_at, head_yaw, head_pitch, min_score, chosen, seen or "none",
        )

    @classmethod
    def face_3d(cls, face: Face2D, features: VisionFeatures) -> Face3D:
        """Return where a face seen in the image is, in the world frame."""
        camera = features.camera
        distance_m = camera.distance_of(face.width_px, cls.AVERAGE_FACE_WIDTH_M)
        if face.nose_x_norm is not None:  # SPIKE: undistorted when UNDISTORT is on
            nose_camera_m = np.array(
                [face.nose_x_norm * distance_m, face.nose_y_norm * distance_m, distance_m]
            )
        else:
            nose_camera_m = camera.point_at(face.nose_x_px, face.nose_y_px, distance_m)
        x_m, y_m, z_m = camera_to_world(nose_camera_m, features.measured_head_pose)
        return Face3D(x_m=float(x_m), y_m=float(y_m), z_m=float(z_m))

    def _while_robot_moves(self, features: VisionFeatures) -> None:
        """Count absence, and a face not yet in view, again from scratch once the move is over.

        The robot's own move blurs or turns the camera: no evidence either way.
        A face seen too briefly to count yet must then be seen anew, without a
        break, and the tracker starts over.
        """
        self._unseen_since = None
        self._tracker.forget()
        if not self._in_view:
            self._first_seen_at = None

    def _follow_face(self, t: float, face: Face3D) -> None:
        """Note a face seen at `t`: it appears once seen long enough, then is followed."""
        if self._first_seen_at is None:
            self._first_seen_at = t
        self._last_seen_at = t
        self._unseen_since = None
        tracked = self._tracker.update(face, t)
        if T("LOG_TRACKED"):
            logger.info(
                "DBG tracked t=%.3f pos=(%.3f,%.3f,%.3f) vel=(%.3f,%.3f,%.3f)",
                tracked.at, tracked.position.x_m, tracked.position.y_m, tracked.position.z_m,
                *tracked.velocity_m_s,
            )
        seen_long_enough = t - self._first_seen_at >= T("APPEAR_AFTER_S")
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
            self._tracker.forget()
            return
        if self._unseen_since is None:
            self._unseen_since = t
        unseen_long_enough = t - self._unseen_since >= T("DISAPPEAR_AFTER_S")
        if unseen_long_enough:
            self._in_view = False
            self._first_seen_at = None
            self._unseen_since = None
            self._tracker.forget()
            self._facts.record_face_lost(self._last_seen_at)
            logger.info("Face lost")


def _angle_deg(a: Face3D, b: Face3D) -> float:
    """SPIKE: the angle between two points, seen from the neutral head."""
    u = np.array([a.x_m, a.y_m, a.z_m])
    v = np.array([b.x_m, b.y_m, b.z_m])
    cos = float(u @ v / (np.linalg.norm(u) * np.linalg.norm(v)))
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))
