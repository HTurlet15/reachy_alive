"""The face tracker: one face followed from image to image, as in a textbook tracking loop."""

import numpy as np

from reachy_alive.frames import angle_between_rad
from reachy_alive.state.vision_facts import FaceTrack


class FaceTracker:
    """Tracks one face from image to image: associate, correct.

    The textbook tracking loop, for each image:
    Step 1 - Predict: where the face was last seen (VisionSense._predict): it
        moves less than a crop between two images.
    Step 2 - Search: a crop around it, or the whole image (VisionSense._search).
    Step 3 - Detect: the faces in that region (VisionSense._detect, with the
        SDK's FaceDetector).
    Step 4 - Associate: where the face tracked should be now, from its speed;
        a face seen near it is the same face (FaceTracker._associate).
    Step 5 - Correct: the track moved toward that face (FaceFilter.update).

    Until the face is confirmed (in view), it takes the nearest face; then
    only the one within SAME_FACE_DEG of the prediction: another face is not it.
    """

    # How far from where the face in view is tracked a face can be and still
    # be it. Tested on the robot: a phone held nearer no longer steals the attention.
    SAME_FACE_DEG = 20.0

    def __init__(self) -> None:
        """Start with no face tracked."""
        self._filter = FaceFilter()

    def forget(self) -> None:
        """Forget the face tracked: the next one starts over."""
        self._filter.forget()

    def track(
        self,
        noses_world_m: list[tuple[float, float, float]],
        perceived_at: float,
        is_confirmed: bool,
    ) -> FaceTrack | None:
        """Track the face through one image; return its track, or None if it isn't seen.

        Args:
            noses_world_m: Where the nose of each face seen is, in the world
                frame, nearest first.
            perceived_at: When the image was taken (time.monotonic()).
            is_confirmed: Whether the face tracked is in view: only then must
                a face be the same one to be taken.
        """
        # Step 4 - Associate
        predicted_world_m = self._filter.predicted_position_world_m_at(perceived_at)
        nose_world_m = self._associate(noses_world_m, predicted_world_m, is_confirmed)
        if nose_world_m is None:
            return None

        # Step 5 - Correct
        return self._filter.update(nose_world_m, predicted_world_m, perceived_at)

    def _associate(self, noses_world_m, predicted_world_m, is_confirmed: bool):
        """Return the nose seen that is the face tracked, or None.

        Until the face is confirmed, the nearest; then the one nearest where it
        should be now, within SAME_FACE_DEG.
        """
        if is_confirmed and predicted_world_m is not None:
            noses_world_m = sorted(
                (
                    nose
                    for nose in noses_world_m
                    if self._angle_deg(nose, predicted_world_m) <= self.SAME_FACE_DEG
                ),
                key=lambda nose: self._angle_deg(nose, predicted_world_m),
            )
        return noses_world_m[0] if noses_world_m else None

    @staticmethod
    def _angle_deg(nose_world_m, other_world_m) -> float:
        """Return the angle between two faces, seen from the neutral head, in degrees."""
        return float(np.degrees(angle_between_rad(nose_world_m, other_world_m)))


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

    def update(
        self,
        nose_world_m: tuple[float, float, float],
        predicted_world_m: tuple[float, float, float] | None,
        perceived_at: float,
    ) -> FaceTrack:
        """Take in the face seen in the image taken at perceived_at, and return its track.

        Args:
            nose_world_m: Where the face seen is, in the world frame.
            predicted_world_m: Where the face tracked should be at perceived_at,
                from predicted_position_world_m_at; None if no face is tracked.
            perceived_at: When the image was taken (time.monotonic()).
        """
        if self._track is None:
            return self._start(nose_world_m, perceived_at)
        predicted_world_m = np.array(predicted_world_m)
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
