"""Face following: the robot looks at a face, and follows it while the face holds its attention.

Three classes, one job each: FaceAttention decides when to look,
HeadAim where, and FaceFollowingReflex puts them together into a Proposal.
"""

import logging
from enum import Enum

import numpy as np

from reachy_alive.decision.proposal import LookAt, Proposal
from reachy_alive.frames import direction_of
from reachy_alive.state.hearing_facts import HearingFacts
from reachy_alive.state.robot_state import RobotState
from reachy_alive.state.vision_facts import FaceTrack, VisionFacts

logger = logging.getLogger(__name__)


class FaceFollowingReflex:
    """Looks at a face when it appears, follows it, and lets go once attention ends.

    A continuous reflex: the ActionSelector asks it on every tick the robot is
    free, in its own slot below the page, and it proposes only when where to
    look changes. While its attention is on a face, the ActionSelector plays
    no idle move. It only proposes directions: the head turns toward the
    face, and the body follows if the turn is large. Letting go brings the
    head back over the body, which stays where it turned.
    """

    def __init__(self, vision: VisionFacts, hearing: HearingFacts, robot: RobotState) -> None:
        """Keep where the facts are read.

        Args:
            vision: Read the faces in view.
            hearing: Read whether someone speaks.
            robot: Read the last pose sent, for where the body faces.
        """
        self._vision = vision
        self._robot = robot
        self._attention = FaceAttention(vision, hearing)
        self._aim = HeadAim()

    def propose(self, now: float) -> Proposal | None:
        """Propose to look at a face, to follow it, or to let go of it; otherwise None.

        Args:
            now: This tick's time.monotonic() reading.
        """
        change = self._attention.update(now)
        if change is AttentionChange.STARTED:
            look_at = self._aim.start(self._vision.main_face())
            logger.info(
                "Face in view: looking %.0f° %s, %.0f° %s",
                abs(np.degrees(look_at.yaw_world_rad)),
                "left" if look_at.yaw_world_rad >= 0 else "right",
                abs(np.degrees(look_at.pitch_world_rad)),
                "down" if look_at.pitch_world_rad >= 0 else "up",
            )
            return Proposal(source="face_following", look_at=look_at)
        if change is AttentionChange.ENDED:
            logger.info("Letting go of the face")
            look_at = self._aim.back_over_body(self._body_yaw_world_rad())
            return Proposal(source="face_following", look_at=look_at)
        face = self._vision.main_face()
        if not self._attention.is_on_face(now) or face is None:
            return None
        look_at = self._aim.follow(face)
        return None if look_at is None else Proposal(source="face_following", look_at=look_at)

    def is_on_face(self, now: float) -> bool:
        """Return whether the robot's attention is on a face (see FaceAttention)."""
        return self._attention.is_on_face(now)

    def off_face_for_s(self, now: float) -> float:
        """Return how long the robot's attention has been off any face (see FaceAttention)."""
        return self._attention.off_face_for_s(now)

    def _body_yaw_world_rad(self) -> float:
        """Return where the body faced in the last pose sent: 0 is the robot's front."""
        last_pose_sent = self._robot.last_commanded_pose()
        if last_pose_sent is None or last_pose_sent.body_yaw_world_rad is None:
            return 0.0
        return last_pose_sent.body_yaw_world_rad


class AttentionChange(Enum):
    """What changed in the robot's attention on one tick."""

    STARTED = "started"
    ENDED = "ended"


class FaceAttention:
    """When to look: whether the robot's attention is on a face.

    It reacts to each appearance once: a face that stays in view is not a new
    one. The attention stays on the face while it is in view, and
    HOLD_AFTER_FACE_LOST_S after the detector is sure it is lost, but never
    more than FACE_INTEREST_MAX_S after the interest was last renewed: when
    the face appeared, or while someone speaks with the face in view. So
    speech alone holds nothing: a lost face is let go of soon, even while
    someone speaks. A face that comes back brings the attention back, and
    someone speaking while a face is in view brings it back to that face.
    """

    # How long it keeps looking at the empty spot once the detector is sure
    # the face is lost (face_loss_confirmed_at); the detector already waited
    # DISAPPEAR_AFTER_S for that. Tuned on the robot: 0, about 1.2 s after the
    # last sighting in all; longer leaves it staring where nobody is.
    HOLD_AFTER_FACE_LOST_S = 0.0
    # How long a face in view keeps its interest once it was last renewed.
    # A cap, not a measure: habituation will decide how long a face is worth looking at.
    FACE_INTEREST_MAX_S = 10.0

    def __init__(self, vision: VisionFacts, hearing: HearingFacts) -> None:
        """Start with the attention on no face.

        Args:
            vision: Read the faces in view.
            hearing: Read whether someone speaks.
        """
        self._vision = vision
        self._hearing = hearing
        # When the face it last reacted to appeared; None before the first one.
        self._reacted_to_appearance_at: float | None = None
        # When the interest in that face was last renewed; None before the first one.
        self._interest_renewed_at: float | None = None
        # Whether the attention was put on that face and not released yet: a latch,
        # set by _start and cleared by update; is_on_face also checks the interest.
        self._attention_held = False
        # When its attention last ended; None before the first time.
        self._ended_at: float | None = None

    def update(self, now: float) -> AttentionChange | None:
        """Read the faces and speech on this tick, and return what changed, if anything.

        Args:
            now: This tick's time.monotonic() reading.
        """
        appeared_at = self._vision.face_appeared_at()
        face_in_view = appeared_at is not None
        speaking_in_view = face_in_view and self._hearing.speech_started_at() is not None

        # 1. A new face: attention starts, even if it was on where a lost face had been.
        if face_in_view and appeared_at != self._reacted_to_appearance_at:
            self._interest_renewed_at = appeared_at
            return self._start(appeared_at)

        # 2. Someone speaks with a face in view: the interest is renewed, and
        # the attention comes back to the face if it had ended.
        if speaking_in_view:
            self._interest_renewed_at = now
            if not self._attention_held:
                return self._start(appeared_at)

        # 3. On a face: the attention ends once the face is no longer interesting.
        if self._attention_held and not self._face_still_interesting(now):
            self._attention_held = False
            self._ended_at = now
            return AttentionChange.ENDED
        return None

    def is_on_face(self, now: float) -> bool:
        """Return whether the attention is on a face that is still interesting.

        Args:
            now: This tick's time.monotonic() reading.
        """
        return self._attention_held and self._face_still_interesting(now)

    def off_face_for_s(self, now: float) -> float:
        """Return how long the attention has been off any face; 0 while it is on one.

        Infinite before it was ever on one.

        Args:
            now: This tick's time.monotonic() reading.
        """
        if self.is_on_face(now):
            return 0.0
        if self._ended_at is None:
            return float("inf")
        return now - self._ended_at

    def _start(self, appeared_at: float) -> AttentionChange | None:
        """Put the attention on the face in view; nothing if no face is there to look at yet."""
        if self._vision.main_face() is None:
            return None
        self._reacted_to_appearance_at = appeared_at
        self._attention_held = True
        return AttentionChange.STARTED

    def _face_still_interesting(self, now: float) -> bool:
        """Return whether the face still holds the interest.

        While it is in view, and HOLD_AFTER_FACE_LOST_S after the detector was
        sure it was lost; never more than FACE_INTEREST_MAX_S after the
        interest was last renewed.
        """
        if now - self._interest_renewed_at >= self.FACE_INTEREST_MAX_S:
            return False
        face_in_view = self._vision.face_appeared_at() is not None
        if face_in_view:
            return True
        loss_confirmed_at = self._vision.face_loss_confirmed_at()
        if loss_confirmed_at is None:
            return False
        return now - loss_confirmed_at < self.HOLD_AFTER_FACE_LOST_S


class HeadAim:
    """Where to look: the head's aim at a face, a little below it, re-aimed only when it moves.

    It returns LookAt orders, and remembers the last aim at the face.
    """

    # How long the head takes to turn. Checked on the robot in the face-tracking spike.
    TURN_DURATION_S = 1.0
    # How far below the face it looks: it feels better than straight into
    # the eyes, and points the microphones at the mouth. Pollen's daemon uses
    # 15°; tuned on the robot: 5° looks too high, 10° right.
    LOOK_BELOW_FACE_DEG = 10.0
    # Below this, the face's jitter: no re-aim. A still face jitters 0.3 to 0.4° (median),
    # under 1.2° 95 % of the time; checked on the robot in the face-tracking spike.
    FOLLOW_THRESHOLD_DEG = 2.0
    # How long a re-aim takes. Tuned on the robot: 0.3 s keeps up better than 0.5 s.
    FOLLOW_DURATION_S = 0.3

    def __init__(self) -> None:
        """Start with no aim at a face."""
        # Where it last aimed at a face: yaw, then pitch; None before the first one.
        self._aim_world_rad: tuple[float, float] | None = None

    def start(self, face: FaceTrack) -> LookAt:
        """Aim at a face the attention just turned to, and turn there in TURN_DURATION_S."""
        self._aim_world_rad = self._aim_at(face)
        return self._look_at(self._aim_world_rad, self.TURN_DURATION_S)

    def follow(self, face: FaceTrack) -> LookAt | None:
        """Re-aim at the face followed once the aim moved more than FOLLOW_THRESHOLD_DEG."""
        aim_world_rad = self._aim_at(face)
        yaw_moved_rad = aim_world_rad[0] - self._aim_world_rad[0]
        pitch_moved_rad = aim_world_rad[1] - self._aim_world_rad[1]
        aim_moved_rad = np.hypot(yaw_moved_rad, pitch_moved_rad)
        if aim_moved_rad <= np.deg2rad(self.FOLLOW_THRESHOLD_DEG):
            return None
        self._aim_world_rad = aim_world_rad
        return self._look_at(aim_world_rad, self.FOLLOW_DURATION_S)

    def back_over_body(self, body_yaw_world_rad: float) -> LookAt:
        """Return the head over the body, level, in TURN_DURATION_S: where it looks once it lets go.

        Args:
            body_yaw_world_rad: Where the body faces, left of the robot's front.
        """
        return LookAt(
            yaw_world_rad=body_yaw_world_rad, pitch_world_rad=0.0, duration_s=self.TURN_DURATION_S
        )

    def _aim_at(self, face: FaceTrack) -> tuple[float, float]:
        """Return where to look at face, a little below it: yaw, then pitch."""
        yaw_world_rad, pitch_world_rad = direction_of(face.position_world_m)
        return yaw_world_rad, pitch_world_rad + np.deg2rad(self.LOOK_BELOW_FACE_DEG)

    @staticmethod
    def _look_at(aim_world_rad: tuple[float, float], duration_s: float) -> LookAt:
        """Return the order to turn to aim_world_rad in duration_s."""
        yaw_world_rad, pitch_world_rad = aim_world_rad
        return LookAt(
            yaw_world_rad=yaw_world_rad, pitch_world_rad=pitch_world_rad, duration_s=duration_s
        )
