"""Face presence: whether someone is in view, from the faces the vision sense sees."""

import logging

from reachy_alive.perception.detector import Detector
from reachy_alive.perception.vision.face_tracker import FaceTracker
from reachy_alive.perception.vision.vision_measurements import VisionMeasurements
from reachy_alive.state.robot_state import RobotSnapshot, RobotState
from reachy_alive.state.vision_facts import FaceTrack, VisionFacts

logger = logging.getLogger(__name__)


class FacePresenceDetector(Detector):
    """Decides when a face appears and leaves, despite the face detector's flickers.

    A face appears once seen without a break for APPEAR_AFTER_S, and leaves once
    unseen for DISAPPEAR_AFTER_S. The facts keep when it was really first and
    last seen: the delays only make the detector sure. A face counts as seen
    from START_SCORE; once in view, from END_SCORE. Its FaceTracker follows
    the face from image to image. In tracking words: it confirms a track,
    then deletes it.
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

    def __init__(self, facts: VisionFacts, robot: RobotState) -> None:
        """Start with no face in view."""
        super().__init__(facts, robot)
        self._tracker = FaceTracker()
        self.forget()

    def forget(self) -> None:
        """Forget the face in view, without recording that it left: the robot stopped looking."""
        self._in_view = False
        self._first_seen_at: float | None = None
        self._unseen_started_at: float | None = None
        self._tracker.forget()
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
        # Nearest first: the sense sorts them.
        faces = [face for face in measurements.faces if face.score >= min_score]
        track = self._tracker.track(faces, measurements, measured_pose.T_world_head, self._in_view)
        if track is not None:
            self._on_face_seen(perceived_at, track)
        else:
            self._on_no_face(perceived_at)
        self._facts.record_image_judged(perceived_at)

    def _on_disturbed(self, measurements: VisionMeasurements, robot: RobotSnapshot) -> None:
        """Count absence, and a face not yet in view, again from scratch once the move is over.

        The robot's own move blurs or turns the camera: no evidence either way.
        A face seen too briefly to count yet must then be seen anew, without a
        break, and the tracker starts over.
        """
        self._unseen_started_at = None
        self._tracker.forget()
        if not self._in_view:
            self._first_seen_at = None

    def _on_face_seen(self, perceived_at: float, track: FaceTrack) -> None:
        """Note a face seen at perceived_at: it appears once seen long enough."""
        if self._first_seen_at is None:
            self._first_seen_at = perceived_at
        self._unseen_started_at = None
        seen_long_enough = perceived_at - self._first_seen_at >= self.APPEAR_AFTER_S
        if self._in_view:
            self._facts.record_face_seen(track)
        elif seen_long_enough:
            self._in_view = True
            self._facts.record_face_appeared(self._first_seen_at, track)
            logger.info("Face appeared, %.1f m away", track.distance_m)

    def _on_no_face(self, perceived_at: float) -> None:
        """Note that no face is seen at perceived_at.

        A face seen too briefly to count yet is forgotten: it must be seen anew,
        without a break. A face in view leaves once unseen long enough.
        """
        if not self._in_view:
            self._first_seen_at = None  # a break: the face must be seen anew
            self._tracker.forget()
            return
        if self._unseen_started_at is None:
            self._unseen_started_at = perceived_at
        unseen_long_enough = perceived_at - self._unseen_started_at >= self.DISAPPEAR_AFTER_S
        if unseen_long_enough:
            self._in_view = False
            self._first_seen_at = None
            self._unseen_started_at = None
            self._tracker.forget()
            self._facts.record_face_lost(perceived_at)
            logger.info("Face lost")
