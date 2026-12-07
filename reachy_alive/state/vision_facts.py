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

    def angle_deg_to(self, other: "Face3D") -> float:
        """Return the angle between this face and other, seen from the neutral head."""
        this = np.array([self.x_m, self.y_m, self.z_m])
        that = np.array([other.x_m, other.y_m, other.z_m])
        cos = this @ that / (np.linalg.norm(this) * np.linalg.norm(that))
        return float(np.degrees(np.arccos(np.clip(cos, -1.0, 1.0))))


@dataclass(frozen=True)
class TrackedFace:
    """A face followed from image to image: where it is, and how fast it moves.

    Attributes:
        at: When it was there: when the latest image was grabbed (time.monotonic()).
        position: Where it was then, smoothed.
        velocity_m_s: How fast it moves along x, y and z, in meters per second.
    """

    at: float
    position: Face3D
    velocity_m_s: tuple[float, float, float]

    def position_at(self, t: float) -> Face3D:
        """Return where the face will be at `t` (time.monotonic()), if it keeps its speed."""
        elapsed_s = t - self.at
        x_speed, y_speed, z_speed = self.velocity_m_s
        return Face3D(
            x_m=self.position.x_m + x_speed * elapsed_s,
            y_m=self.position.y_m + y_speed * elapsed_s,
            z_m=self.position.z_m + z_speed * elapsed_s,
        )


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
        self._main_face: TrackedFace | None = None

    # Face presence. Written by FacePresenceDetector.

    def record_face_appeared(self, at: float, face: TrackedFace) -> None:
        """Record that a face appeared at `at` (time.monotonic()), and where it is."""
        with self._lock:
            self._face_seen_since = at
            self._main_face = face

    def record_main_face(self, face: TrackedFace) -> None:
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

    def main_face(self) -> TrackedFace | None:
        """Return the face followed, or None if none is in view.

        Once a face is in view, it stays the one followed, even if a nearer
        face appears.
        """
        with self._lock:
            return self._main_face
