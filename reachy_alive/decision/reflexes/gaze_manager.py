"""The gaze: the robot looks at a face, and follows it for as long as it shows interest."""

import logging

import numpy as np

from reachy_alive.decision.proposal import LookAt, Proposal
from reachy_alive.state.hearing_facts import HearingFacts
from reachy_alive.state.robot_state import RobotState
from reachy_alive.state.vision_facts import Face3D, TrackedFace, VisionFacts

logger = logging.getLogger(__name__)


class GazeManager:
    """Looks at a face when it appears, follows it, and lets go once interest fades.

    A continuous behaviour: the ActionSelector asks it on every tick the robot
    is free, and it proposes only when where to look changes. While someone
    holds its attention, the ActionSelector plays no idle move.

    It reacts to each appearance once: a face that stays in view is not a
    new one. The face holds its interest while in view, and FACE_HOLD_S after
    it was last seen, but never more than FACE_INTEREST_MAX_S after the
    interest was last renewed: when the face appeared, or while someone
    speaks with the face in view. So speech alone holds nothing: a lost face
    is let go of soon, even while someone speaks. A face that comes back is
    looked at again, and someone speaking while a face is in view brings its
    gaze back to that face. While it looks, it follows where the face is
    tracked, and re-aims once that aim moves more than FOLLOW_THRESHOLD_DEG. It only
    proposes directions: the head turns toward the face, and the body
    follows if the turn is large. Letting go brings the head back over the
    body, which stays where it turned.
    """

    # How long the head takes to turn. Provisional: to check on the robot.
    TURN_DURATION_S = 1.0
    # How far below the face it looks: it feels better than straight into
    # the eyes, and points the microphones at the mouth. Pollen's daemon uses
    # 15°; tuned on the robot: 5° looks too high, 10° right.
    LOOK_BELOW_FACE_DEG = 10.0
    # Below this, the face's jitter: no re-aim. Provisional.
    FOLLOW_THRESHOLD_DEG = 2.0
    # How long a re-aim takes. Tuned on the robot: 0.3 s keeps up better than 0.5 s.
    FOLLOW_DURATION_S = 0.3
    # How long a face keeps its interest once it is no longer seen. Tuned on
    # the robot: longer leaves it staring where nobody is.
    FACE_HOLD_S = 1.0
    # How long a face in view keeps its interest once it was last renewed.
    # Provisional, until habituation decides how long a face is worth looking at.
    FACE_INTEREST_MAX_S = 10.0

    def __init__(self, vision: VisionFacts, hearing: HearingFacts, robot: RobotState) -> None:
        """Keep where the facts are read.

        Args:
            vision: Read the faces in view.
            hearing: Read whether someone speaks.
            robot: Read the last pose sent, for where the body faces.
        """
        self._vision = vision
        self._hearing = hearing
        self._robot = robot
        # When the face it last looked at appeared; None before the first one.
        self._looked_at_appearance_at: float | None = None
        # When the interest in that face was last renewed; None before the first one.
        self._interest_renewed_at: float | None = None
        # Whether it is still looking at that face.
        self._looking = False
        # When it last let go of a face; None before the first one.
        self._let_go_at: float | None = None
        # Where it last aimed at a face: yaw, then pitch; None before the first one.
        self._aim_rad: tuple[float, float] | None = None

    def propose(self, now: float) -> Proposal | None:
        """Propose to look at a face, to follow it, or to let go of it; otherwise None.

        Args:
            now: This tick's time.monotonic() reading.
        """
        appeared_at = self._vision.face_seen_since()
        face_in_view = appeared_at is not None
        speaking_in_view = face_in_view and self._hearing.speaking_since() is not None

        # 1. A new face: it looks, even if it was looking where a lost face had been.
        if face_in_view and appeared_at != self._looked_at_appearance_at:
            self._interest_renewed_at = appeared_at
            return self._look_at_face(appeared_at)

        # 2. Someone speaks with a face in view: the interest is renewed, and it
        # looks back at the face if it had let go.
        if speaking_in_view:
            self._interest_renewed_at = now
            if not self._looking:
                return self._look_at_face(appeared_at)

        # 3. Not looking: nothing more to do.
        if not self._looking:
            return None

        # 4. Looking: it lets go once the interest is gone, otherwise it follows the face.
        if not self._is_interested(now):
            return self._let_go(now)
        if face_in_view:
            return self._follow_face()
        return None

    def holds_attention(self, now: float) -> bool:
        """Return whether someone holds the robot's attention: it looks at them, still interested.

        Args:
            now: This tick's time.monotonic() reading.
        """
        return self._looking and self._is_interested(now)

    def unattended_for_s(self, now: float) -> float:
        """Return how long nobody has held the robot's attention; 0 while someone does.

        Infinite before anyone has: the robot has never been held.

        Args:
            now: This tick's time.monotonic() reading.
        """
        if self.holds_attention(now):
            return 0.0
        if self._let_go_at is None:
            return float("inf")
        return now - self._let_go_at

    def _is_interested(self, now: float) -> bool:
        """Return whether the face still holds the interest.

        While it is in view, and FACE_HOLD_S after it was last seen; never
        more than FACE_INTEREST_MAX_S after the interest was last renewed.
        """
        if now - self._interest_renewed_at >= self.FACE_INTEREST_MAX_S:
            return False
        face_in_view = self._vision.face_seen_since() is not None
        if face_in_view:
            return True
        last_seen_at = max(self._looked_at_appearance_at, self._vision.last_face_lost_at() or 0.0)
        return now - last_seen_at < self.FACE_HOLD_S

    def _look_at_face(self, appeared_at: float) -> Proposal | None:
        """Start looking at the face in view, and propose its direction."""
        face = self._vision.main_face()
        if face is None:
            return None
        self._looked_at_appearance_at = appeared_at
        self._looking = True
        self._aim_rad = self._aim_at(face)
        yaw_rad, pitch_rad = self._aim_rad
        logger.info(
            "Face in view: looking %.0f° %s, %.0f° %s",
            abs(np.degrees(yaw_rad)),
            "left" if yaw_rad >= 0 else "right",
            abs(np.degrees(pitch_rad)),
            "down" if pitch_rad >= 0 else "up",
        )
        return Proposal(
            source="gaze",
            look_at=LookAt(yaw_rad=yaw_rad, pitch_rad=pitch_rad, duration_s=self.TURN_DURATION_S),
        )

    def _follow_face(self) -> Proposal | None:
        """Re-aim at the face in view once the aim moved more than FOLLOW_THRESHOLD_DEG."""
        face = self._vision.main_face()
        if face is None:
            return None
        aim_rad = self._aim_at(face)
        aim_moved_rad = np.hypot(aim_rad[0] - self._aim_rad[0], aim_rad[1] - self._aim_rad[1])
        if aim_moved_rad <= np.deg2rad(self.FOLLOW_THRESHOLD_DEG):
            return None
        self._aim_rad = aim_rad
        yaw_rad, pitch_rad = aim_rad
        return Proposal(
            source="gaze",
            look_at=LookAt(yaw_rad=yaw_rad, pitch_rad=pitch_rad, duration_s=self.FOLLOW_DURATION_S),
        )

    def _aim_at(self, face: TrackedFace) -> tuple[float, float]:
        """Return where to look at face, a little below it: yaw, then pitch."""
        yaw_rad, pitch_rad = self._direction_of(face.position)
        return yaw_rad, pitch_rad + np.deg2rad(self.LOOK_BELOW_FACE_DEG)

    @staticmethod
    def _direction_of(face: Face3D) -> tuple[float, float]:
        """Return the direction of a face from the neutral head, like a LookAt: yaw, then pitch."""
        yaw_rad = float(np.arctan2(face.y_m, face.x_m))
        pitch_rad = float(np.arctan2(-face.z_m, np.hypot(face.x_m, face.y_m)))
        return yaw_rad, pitch_rad

    def _let_go(self, now: float) -> Proposal:
        """Stop looking, and propose to bring the head back over the body, level."""
        self._looking = False
        self._let_go_at = now
        logger.info("Letting go of the face")
        return Proposal(
            source="gaze",
            look_at=LookAt(
                yaw_rad=self._body_yaw_rad(),
                pitch_rad=0.0,
                duration_s=self.TURN_DURATION_S,
            ),
        )

    def _body_yaw_rad(self) -> float:
        """Return where the body faced in the last pose sent: 0 is the robot's front."""
        last_pose_sent = self._robot.last_commanded_pose()
        if last_pose_sent is None or last_pose_sent.body_yaw is None:
            return 0.0
        return last_pose_sent.body_yaw
