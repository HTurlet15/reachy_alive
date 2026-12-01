"""Follows a face from image to image: where it is, and how fast it moves."""

import numpy as np

from reachy_alive.brain.sensory_cortex.vision.vision_facts import Face3D, TrackedFace
from reachy_alive.spike.tuning import T


class FaceTracker:
    """An alpha-beta filter on the face's position in the world frame.

    Each image, it predicts where the face should be from its speed, then
    moves the position by ALPHA of the gap to the face seen, and the speed by
    BETA of it. A face seen farther than GATE_M from the prediction is
    skipped once; seen there again, the tracker starts over from it.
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

    def predicted_at(self, t: float) -> Face3D | None:
        """SPIKE: where the face followed should be at t, or None."""
        return None if self._tracked is None else self._tracked.position_at(t)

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
        if np.linalg.norm(gap_m) > T("GATE_M"):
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
        x_m, y_m, z_m = np.array([predicted.x_m, predicted.y_m, predicted.z_m]) + T("ALPHA") * gap_m
        velocity_m_s = np.array(self._tracked.velocity_m_s) + T("BETA") / dt_s * gap_m
        self._tracked = TrackedFace(
            at=at,
            position=Face3D(x_m=float(x_m), y_m=float(y_m), z_m=float(z_m)),
            velocity_m_s=tuple(float(speed) for speed in velocity_m_s),
        )
        self._skipped_last = False
        return self._tracked
