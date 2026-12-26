"""Face following: the robot looks at a face, and follows it while the face holds its attention.

FaceAttention decides when to look, HeadAim decides where, and FaceFollowing
puts them together into a Proposal. decision/reflexes/README.md walks through
one face, and tests/stories/test_following_a_face.py runs that walk-through.
"""

import logging
from enum import Enum

import numpy as np

from reachy_alive.decision.proposal import LookAt, Proposal, TickResult
from reachy_alive.frames import direction_of
from reachy_alive.state.state import StateSnapshot
from reachy_alive.state.vision_facts import FaceTrack, VisionSnapshot

logger = logging.getLogger(__name__)


class AttentionChange(Enum):
    """What changed in the robot's attention on one tick."""

    STARTED = "started"
    ENDED = "ended"


class FaceFollowing:
    """Looks at a face when it appears, follows it, and lets go once attention ends.

    A continuous behaviour: ticked whenever no move plays, it proposes only when
    where to look changes. Letting go brings the head back over the body, which
    stays where it turned.
    """

    def __init__(self) -> None:
        """Start with the attention on no face, and no aim."""
        self._attention = FaceAttention()
        self._aim = HeadAim()

    def tick(self, snapshot: StateSnapshot, now: float) -> TickResult:
        """Return this tick's order, if any, and whether it is active.

        Reads: snapshot.vision, snapshot.hearing, and snapshot.robot for where
        the body faces.

        Args:
            snapshot: The state at this tick.
            now: This tick's time.monotonic() reading.
        """
        change = self._attention.update(snapshot, now)
        return TickResult(
            proposal=self._proposal(change, snapshot, now),
            is_running=self._attention.is_held(),
            idle_for_s=self._attention.idle_for_s(now),
        )

    def _proposal(
        self, change: AttentionChange | None, snapshot: StateSnapshot, now: float
    ) -> Proposal | None:
        """Return this tick's order: look at a face, follow it, or let go; otherwise None.

        - Case 1 - Start: the attention just turned to a face; the head turns toward it.
        - Case 2 - Let go: the attention just ended; the head comes back over the body.
        - Case 3 - Follow: the attention stays on a face in view; the head re-aims
          only if the face moved (HeadAim.follow).
        """
        vision = snapshot.vision

        # Case 1 - Start
        if change is AttentionChange.STARTED:
            look_at = self._aim.start(vision.last_face_track)
            logger.info(
                "Face in view: looking at yaw %.0f°, pitch %.0f° (left and down positive)",
                np.degrees(look_at.yaw_world_rad),
                np.degrees(look_at.pitch_world_rad),
            )
            return Proposal(source="face_following", look_at=look_at)

        # Case 2 - Let go
        if change is AttentionChange.ENDED:
            logger.info("Letting go of the face")
            look_at = self._aim.back_over_body(_body_yaw_world_rad(snapshot))
            return Proposal(source="face_following", look_at=look_at)

        # Case 3 - Follow
        if not self._attention.is_held() or not vision.is_face_in_view:
            return None
        look_at = self._aim.follow(vision.last_face_track, vision.last_image_at, now)
        return None if look_at is None else Proposal(source="face_following", look_at=look_at)


def _body_yaw_world_rad(snapshot: StateSnapshot) -> float:
    """Return where the body faced in the last pose sent: 0 is the robot's front."""
    last_pose_sent = snapshot.robot.last_commanded_pose
    if last_pose_sent is None or last_pose_sent.body_yaw_world_rad is None:
        return 0.0
    return last_pose_sent.body_yaw_world_rad


class FaceAttention:
    """When to look: whether the robot's attention is on a face.

    - It starts when a face appears, once per appearance, or when someone
      speaks while a face is in view.
    - It ends once the face is lost, even if someone speaks, or
      FACE_INTEREST_MAX_S after the interest was last renewed: when the face
      appeared, or someone last spoke with it in view.

    update decides once per tick; is_held and idle_for_s give that decision.
    """

    # On top of the detector's own wait, DISAPPEAR_AFTER_S. Tuned on the robot:
    # longer leaves it staring where nobody is.
    HOLD_AFTER_FACE_LOST_S = 0.0
    # A cap, not a measure: habituation will decide how long a face is worth looking at.
    FACE_INTEREST_MAX_S = 10.0

    def __init__(self) -> None:
        """Start with the attention on no face."""
        # When the face it last reacted to appeared; None before the first one.
        self._reacted_to_appearance_at: float | None = None
        # When the interest in that face was last renewed; None before the first one.
        self._interest_renewed_at: float | None = None
        # Whether the attention is on a face, as the last update decided.
        self._attention_held = False
        # When its attention last ended; None before the first time.
        self._ended_at: float | None = None

    def update(self, snapshot: StateSnapshot, now: float) -> AttentionChange | None:
        """Decide this tick's attention, and return what changed.

        Reads: snapshot.vision, snapshot.hearing.

        Args:
            snapshot: The state at this tick.
            now: This tick's time.monotonic() reading.
        """
        vision = snapshot.vision
        appeared_at = vision.last_face_appeared_at
        speaking_in_view = vision.is_face_in_view and snapshot.hearing.is_speaking

        # 1. A new face: attention starts, even if it was on where a lost face had been.
        if vision.is_face_in_view and appeared_at != self._reacted_to_appearance_at:
            self._interest_renewed_at = appeared_at
            return self._start(appeared_at)

        # 2. Someone speaks with a face in view: the interest is renewed, and
        # the attention comes back to the face if it had ended.
        if speaking_in_view:
            self._interest_renewed_at = now
            if not self._attention_held:
                return self._start(appeared_at)

        # 3. On a face: the attention ends once the face is no longer interesting.
        if self._attention_held and not self._face_still_interesting(vision, now):
            self._attention_held = False
            self._ended_at = now
            return AttentionChange.ENDED
        return None

    def is_held(self) -> bool:
        """Return whether the attention is on a face, as this tick's update decided."""
        return self._attention_held

    def idle_for_s(self, now: float) -> float:
        """Return how long the attention has been off any face; 0 while it is on one.

        Infinite before it was ever on one.

        Args:
            now: This tick's time.monotonic() reading.
        """
        if self._attention_held:
            return 0.0
        if self._ended_at is None:
            return float("inf")
        return now - self._ended_at

    def _start(self, appeared_at: float) -> AttentionChange:
        """Put the attention on the face in view."""
        self._reacted_to_appearance_at = appeared_at
        self._attention_held = True
        return AttentionChange.STARTED

    def _face_still_interesting(self, vision: VisionSnapshot, now: float) -> bool:
        """Return whether the face still holds the interest."""
        if now - self._interest_renewed_at >= self.FACE_INTEREST_MAX_S:
            return False
        if vision.is_face_in_view:
            return True
        loss_confirmed_at = vision.last_face_loss_confirmed_at
        if loss_confirmed_at is None:
            return False
        return now - loss_confirmed_at < self.HOLD_AFTER_FACE_LOST_S


class HeadAim:
    """Where to look: the head's aim at a face, a little below it, re-aimed only when it moves."""

    # Checked on the robot.
    TURN_DURATION_S = 1.0
    # It feels better than straight into the eyes, and points the microphones at
    # the mouth. Tuned on the robot: 5° looks too high.
    LOOK_BELOW_FACE_DEG = 10.0
    # Above the jitter of a still face: under 1.2° 95 % of the time, measured on the robot.
    FOLLOW_THRESHOLD_DEG = 2.0
    # Tuned on the robot: 0.3 s keeps up better than 0.5 s.
    FOLLOW_DURATION_S = 0.3
    # Coasting: a face unseen is looked for along its path, up to COAST_S of it.
    # It starts after a bit more than one image (VisionSense.PERIOD_S): one missed is a flicker.
    COAST_AFTER_S = 0.25
    COAST_S = 0.5
    # From where the face was last seen. Checked on the robot: 12° was too short.
    COAST_MAX_DEG = 30.0

    def __init__(self) -> None:
        """Start with no aim at a face."""
        # Where it last aimed at a face: yaw, then pitch; None before the first one.
        self._aim_world_rad: tuple[float, float] | None = None

    def start(self, last_face_track: FaceTrack) -> LookAt:
        """Aim at a face the attention just turned to, and turn there in TURN_DURATION_S."""
        self._aim_world_rad = self._offset_aim(direction_of(last_face_track.position_world_m))
        return self._look_at(self._aim_world_rad, self.TURN_DURATION_S)

    def follow(
        self, last_face_track: FaceTrack, last_image_at: float | None, now: float
    ) -> LookAt | None:
        """Re-aim at the face it follows, in five steps; None if the head should stay.

        - Step 1 - Target: the face's direction, where it was last seen.
        - Step 2 - Coasting: if the face is unseen, the target moves along its path.
        - Step 3 - Aim offset: LOOK_BELOW_FACE_DEG below the target.
        - Step 4 - Threshold: stop there if the aim moved less than
          FOLLOW_THRESHOLD_DEG, the face's jitter.
        - Step 5 - Re-aim: turn to the new aim in FOLLOW_DURATION_S.

        Args:
            last_face_track: The track of the face followed, as last seen.
            last_image_at: When the last image the detector judged was taken.
            now: This tick's time.monotonic() reading.
        """
        # Step 1 - Target
        target_world_rad = direction_of(last_face_track.position_world_m)

        # Step 2 - Coasting
        target_world_rad = self._coast(last_face_track, last_image_at, target_world_rad, now)

        # Step 3 - Aim offset
        aim_world_rad = self._offset_aim(target_world_rad)

        # Step 4 - Threshold
        if not self._past_threshold(aim_world_rad):
            return None

        # Step 5 - Re-aim
        self._aim_world_rad = aim_world_rad
        return self._look_at(aim_world_rad, self.FOLLOW_DURATION_S)

    def back_over_body(self, body_yaw_world_rad: float) -> LookAt:
        """Return the order to bring the head back over the body, level.

        Args:
            body_yaw_world_rad: Where the body faces, left of the robot's front.
        """
        return LookAt(
            yaw_world_rad=body_yaw_world_rad, pitch_world_rad=0.0, duration_s=self.TURN_DURATION_S
        )

    def _coast(
        self,
        last_face_track: FaceTrack,
        last_image_at: float | None,
        target_world_rad: tuple[float, float],
        now: float,
    ) -> tuple[float, float]:
        """Return the target moved along the face's path once it is unseen; unchanged before.

        Args:
            last_face_track: The track of the face followed, with its speed.
            last_image_at: When the last image the detector judged was taken.
            target_world_rad: Where the face was last seen: yaw, then pitch.
            now: This tick's time.monotonic() reading.
        """
        # The track's age alone is not enough: it includes the time taken to find the face.
        seen_in_last_image = last_image_at is None or last_image_at <= last_face_track.perceived_at
        unseen_s = now - last_face_track.perceived_at

        # 1. Still in the last image, or missing for a flicker: no coasting.
        if seen_in_last_image or unseen_s <= self.COAST_AFTER_S:
            return target_world_rad

        # 2. Where the face would be if it kept its speed, COAST_S of path at most.
        coast_s = min(unseen_s, self.COAST_S)
        coasted_world_rad = direction_of(
            last_face_track.position_world_m_at(last_face_track.perceived_at + coast_s)
        )

        # 3. Never farther than COAST_MAX_DEG: the step keeps its direction and gets shorter.
        step_yaw_rad = coasted_world_rad[0] - target_world_rad[0]
        step_pitch_rad = coasted_world_rad[1] - target_world_rad[1]
        step_rad = np.hypot(step_yaw_rad, step_pitch_rad)
        max_step_rad = np.deg2rad(self.COAST_MAX_DEG)
        if step_rad > max_step_rad:
            shorten = max_step_rad / step_rad
            step_yaw_rad, step_pitch_rad = shorten * step_yaw_rad, shorten * step_pitch_rad
        return target_world_rad[0] + step_yaw_rad, target_world_rad[1] + step_pitch_rad

    def _offset_aim(self, target_world_rad: tuple[float, float]) -> tuple[float, float]:
        """Return where to look, LOOK_BELOW_FACE_DEG below a target direction: yaw, then pitch."""
        yaw_world_rad, pitch_world_rad = target_world_rad
        return yaw_world_rad, pitch_world_rad + np.deg2rad(self.LOOK_BELOW_FACE_DEG)

    def _past_threshold(self, aim_world_rad: tuple[float, float]) -> bool:
        """Return whether aim_world_rad is more than FOLLOW_THRESHOLD_DEG from the last aim."""
        yaw_moved_rad = aim_world_rad[0] - self._aim_world_rad[0]
        pitch_moved_rad = aim_world_rad[1] - self._aim_world_rad[1]
        return np.hypot(yaw_moved_rad, pitch_moved_rad) > np.deg2rad(self.FOLLOW_THRESHOLD_DEG)

    @staticmethod
    def _look_at(aim_world_rad: tuple[float, float], duration_s: float) -> LookAt:
        """Return the order to turn to aim_world_rad in duration_s."""
        yaw_world_rad, pitch_world_rad = aim_world_rad
        return LookAt(
            yaw_world_rad=yaw_world_rad, pitch_world_rad=pitch_world_rad, duration_s=duration_s
        )
