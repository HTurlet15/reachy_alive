"""The gaze: the robot looks at a face, and follows it for as long as it shows interest."""

import logging
import time

import numpy as np

from reachy_alive.brain.basal_ganglia.proposal import LookAt, Proposal
from reachy_alive.brain.sensory_cortex.vision.vision_facts import Face3D, TrackedFace
from reachy_alive.shared_state import SharedState
from reachy_alive.spike.tuning import T

logger = logging.getLogger(__name__)


class GazeManager:
    """Looks at a face when it appears, follows it, and lets go once interest fades.

    A continuous behaviour: the ActionSelector asks it on every tick the robot
    is free, and it proposes only when where to look changes. While someone
    holds its attention, the ActionSelector plays no idle move.

    It reacts to each appearance once: a face that stays in view is not a
    new one. Each sign of interest renews it for its own time, and interest
    lasts until the latest one runs out: the face, FACE_HOLD_S after it was
    last seen, but never more than FACE_INTEREST_MAX_S after it appeared;
    speech, SPEECH_HOLD_S after it ended. So a lost face keeps it looking
    where the face was for a while, and a face that comes back is looked at
    again. Someone speaking while a face is in view brings its gaze back to
    that face. While it looks, it follows where the face is tracked, and
    re-aims once that aim moves more than FOLLOW_THRESHOLD_DEG. It only
    proposes directions: the head turns toward the face, and the body
    follows if the turn is large. Letting go brings the head back over the
    body, which stays where it turned.
    """

    # How long the head takes to turn. Provisional: to check on the robot.
    TURN_DURATION_S = 1.0
    # How far below the face it looks: it feels better than straight into
    # the eyes, and points the microphones at the mouth. Pollen's daemon uses
    # 15°. Provisional: to check on the robot.
    LOOK_BELOW_FACE_DEG = 15.0
    # Below this, the face's jitter: no re-aim. Provisional.
    FOLLOW_THRESHOLD_DEG = 2.0
    # How long a re-aim takes. Provisional.
    FOLLOW_DURATION_S = 0.5
    # How long a face keeps its interest once it is no longer seen.
    FACE_HOLD_S = 4.0
    # How long a silent face in view keeps its interest, since it appeared.
    # Provisional, until habituation decides how long a face is worth looking at.
    FACE_INTEREST_MAX_S = 10.0
    # How long speech keeps the interest once it ended.
    SPEECH_HOLD_S = 4.0

    def __init__(self, shared_state: SharedState) -> None:
        """Keep where the facts are read.

        Args:
            shared_state: Read the faces in view, speech, and the last pose sent.
        """
        self._shared_state = shared_state
        # When the face it last looked at appeared; None before the first one.
        self._looked_at_appearance_at: float | None = None
        # Whether it is still looking at that face.
        self._looking = False
        # When it last let go of a face; None before the first one.
        self._let_go_at: float | None = None
        # Where it last aimed at a face: yaw, then pitch; None before the first one.
        self._aim_rad: tuple[float, float] | None = None
        self._following = False  # SPIKE D3d.7: re-aiming since the last image

    def propose(self, now: float) -> Proposal | None:
        """Propose to look at a face, to follow it, or to let go of it; otherwise None.

        Args:
            now: This tick's time.monotonic() reading.
        """
        appeared_at = self._shared_state.vision.face_seen_since()

        # 1. A face it has not looked at yet: it looks, even if it was looking
        # where a lost face had been.
        if appeared_at is not None and appeared_at != self._looked_at_appearance_at:
            return self._look_at_face(appeared_at)

        # 2. Someone speaks while it no longer looks: it looks back at the face in view.
        someone_speaks = self._shared_state.hearing.speaking_since() is not None
        if appeared_at is not None and someone_speaks and not self._looking:
            return self._look_at_face(appeared_at)

        # 3. It is looking: it lets go once interest faded.
        if self._looking and self._interest_faded(now):
            return self._let_go(now)

        # 4. It is looking at a face in view: it follows it.
        if self._looking and appeared_at is not None:
            return self._follow_face()

        # 5. Nothing new.
        return None

    def holds_attention(self, now: float) -> bool:
        """Return whether someone holds the robot's attention: it looks at them, still interested.

        Args:
            now: This tick's time.monotonic() reading.
        """
        return self._looking and not self._interest_faded(now)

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

    def _interest_faded(self, now: float) -> bool:
        """Return whether no sign holds the interest any more: neither the face nor speech."""
        return not (self._face_holds_interest(now) or self._speech_holds_interest(now))

    def _face_holds_interest(self, now: float) -> bool:
        """Return whether the face still holds the interest.

        While it is in view, and FACE_HOLD_S after it was last seen; never
        more than FACE_INTEREST_MAX_S after it appeared.
        """
        if now - self._looked_at_appearance_at >= T("FACE_INTEREST_MAX_S"):
            return False
        vision = self._shared_state.vision
        face_in_view = vision.face_seen_since() is not None
        if face_in_view:
            return True
        last_seen_at = max(self._looked_at_appearance_at, vision.last_face_lost_at() or 0.0)
        return now - last_seen_at < T("FACE_HOLD_S")

    def _speech_holds_interest(self, now: float) -> bool:
        """Return whether speech still holds the interest.

        While someone speaks, and SPEECH_HOLD_S after. Speech counts whoever
        speaks: the robot can't tell whether it comes from the face.
        """
        if T("SPEECH_NEEDS_FACE") and self._shared_state.vision.main_face() is None:
            return False  # SPIKE: a voice keeps it on a face, never on an empty spot
        hearing = self._shared_state.hearing
        someone_speaks = hearing.speaking_since() is not None
        if someone_speaks:
            return True
        last_speech_ended_at = hearing.last_speech_ended_at()
        if last_speech_ended_at is None:
            return False
        return now - last_speech_ended_at < T("SPEECH_HOLD_S")

    def _look_at_face(self, appeared_at: float) -> Proposal | None:
        """Start looking at the face in view, and propose its direction."""
        face = self._shared_state.vision.main_face()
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
        face = self._shared_state.vision.main_face()
        if face is None:
            return None
        aim_rad = self._aim_at(face)
        aim_moved_rad = np.hypot(aim_rad[0] - self._aim_rad[0], aim_rad[1] - self._aim_rad[1])
        if T("HYSTERESIS"):  # SPIKE D3d.7
            threshold_deg = T("STOP_DEG") if self._following else T("START_DEG")
        else:
            threshold_deg = T("FOLLOW_THRESHOLD_DEG")
        if aim_moved_rad <= np.deg2rad(threshold_deg):
            self._following = False
            return None
        self._following = True
        self._aim_rad = aim_rad
        if T("LOG_REAIMS"):
            logger.info(
                "DBG re-aim yaw=%+.1f° pitch=%+.1f° (moved %.1f° > %.1f°)",
                np.degrees(aim_rad[0]), np.degrees(aim_rad[1]),
                np.degrees(aim_moved_rad), threshold_deg,
            )
        yaw_rad, pitch_rad = aim_rad
        return Proposal(
            source="gaze",
            look_at=LookAt(yaw_rad=yaw_rad, pitch_rad=pitch_rad, duration_s=T("FOLLOW_DURATION_S")),
        )

    def _aim_at(self, face: TrackedFace) -> tuple[float, float]:
        """Return where to look at face, a little below it: yaw, then pitch."""
        position = face.position_at(face.at + T("LEAD_S")) if T("PREDICT") else face.position
        unseen_s = time.monotonic() - face.at
        if T("COAST") and unseen_s > T("COAST_AFTER_S"):  # SPIKE D3d.10
            # Not seen for a moment: keep going the way it was going, for at most COAST_S.
            coast_s = min(unseen_s, T("COAST_S"))
            position = face.position_at(face.at + coast_s)
            # SPIKE: never coast farther than COAST_MAX_DEG from where it was last seen.
            yaw0, pitch0 = self._direction_of(face.position)
            yaw1, pitch1 = self._direction_of(position)
            coasted_deg = np.degrees(np.hypot(yaw1 - yaw0, pitch1 - pitch0))
            if coasted_deg > T("COAST_MAX_DEG"):
                position = face.position_at(face.at + coast_s * T("COAST_MAX_DEG") / coasted_deg)
        yaw_rad, pitch_rad = self._direction_of(position)  # SPIKE D3d.5
        return yaw_rad, pitch_rad + np.deg2rad(T("LOOK_BELOW_FACE_DEG"))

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
        last_pose_sent = self._shared_state.last_commanded_pose()
        if last_pose_sent is None or last_pose_sent.body_yaw is None:
            return 0.0
        return last_pose_sent.body_yaw
