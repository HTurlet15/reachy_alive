"""The vision facts: what the vision detectors concluded, for anyone to read."""

import threading
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Face3D:
    """A face in the world frame (frames.py): where its nose is, in meters.

    Attributes:
        x_m: Ahead of the robot.
        y_m: To its left.
        z_m: Above the neutral head.
    """

    x_m: float
    y_m: float
    z_m: float

    @property
    def distance_m(self) -> float:
        """Return how far the face is from the neutral head."""
        return float(np.linalg.norm([self.x_m, self.y_m, self.z_m]))


class VisionFacts:
    """What the robot sees, as facts. Read it as `shared_state.vision`.

    Each change is one event, written whole under the lock: a reader never
    sees a face that appeared without its position.
    """

    def __init__(self) -> None:
        """Start with no face seen."""
        self._lock = threading.Lock()
        self._face_seen_since: float | None = None
        self._last_face_lost_at: float | None = None
        self._main_face: Face3D | None = None

    # Face presence. Written by FacePresenceDetector.

    def record_face_appeared(self, at: float, face: Face3D) -> None:
        """Record that a face appeared at `at` (time.monotonic()), and where it is."""
        with self._lock:
            self._face_seen_since = at
            self._main_face = face

    def record_main_face(self, face: Face3D) -> None:
        """Record where the face in view is now."""
        with self._lock:
            self._main_face = face

    def record_face_lost(self, at: float) -> None:
        """Record that the face left the view at `at` (time.monotonic())."""
        with self._lock:
            self._face_seen_since = None
            self._last_face_lost_at = at
            self._main_face = None

    def forget_face(self) -> None:
        """Forget the face in view without recording that it left: the robot stopped looking."""
        with self._lock:
            self._face_seen_since = None
            self._main_face = None

    def face_seen_since(self) -> float | None:
        """Return since when a face is in view (time.monotonic()), or None if none is."""
        with self._lock:
            return self._face_seen_since

    def last_face_lost_at(self) -> float | None:
        """Return when the last face left the view (time.monotonic()), or None if none did yet."""
        with self._lock:
            return self._last_face_lost_at

    def main_face(self) -> Face3D | None:
        """Return the face in view, the nearest one if several, or None if none is."""
        with self._lock:
            return self._main_face
