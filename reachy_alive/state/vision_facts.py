"""The vision facts: what the vision detectors concluded, for anyone to read."""

import threading
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class FaceTrack:
    """A face followed over several images: where it is, and how fast it moves.

    Positions are where its nose is, in the world frame (frames.py), in meters.

    Attributes:
        perceived_at: When the latest image it was seen in was taken
            (time.monotonic()).
        position_world_m: Where it was then, smoothed: (x ahead, y left, z up).
        velocity_world_m_s: How fast it moves along x, y and z, in meters per second.
    """

    perceived_at: float
    position_world_m: tuple[float, float, float]
    velocity_world_m_s: tuple[float, float, float]

    @property
    def distance_m(self) -> float:
        """Return how far the face is from the neutral head."""
        return float(np.linalg.norm(self.position_world_m))

    def position_world_m_at(self, at: float) -> tuple[float, float, float]:
        """Return where the face will be at `at` (time.monotonic()), if it keeps its speed."""
        elapsed_s = at - self.perceived_at
        return tuple(
            float(position_m + speed_m_s * elapsed_s)
            for position_m, speed_m_s in zip(
                self.position_world_m, self.velocity_world_m_s, strict=True
            )
        )


class VisionFacts:
    """What the robot sees, as facts. Read it as `state.vision`.

    Each change is one event, written whole under the lock: a reader never
    sees a face that appeared without its position.
    """

    def __init__(self) -> None:
        """Start with no face seen."""
        self._lock = threading.Lock()
        self._face_seen_since: float | None = None
        self._last_face_lost_at: float | None = None
        self._main_face: FaceTrack | None = None

    # Face presence. Written by FacePresenceDetector.

    def record_face_appeared(self, at: float, face: FaceTrack) -> None:
        """Record that a face appeared at `at` (time.monotonic()), and where it is."""
        with self._lock:
            self._face_seen_since = at
            self._main_face = face

    def record_main_face(self, face: FaceTrack) -> None:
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

    def main_face(self) -> FaceTrack | None:
        """Return the face followed, or None if none is in view.

        Once a face is in view, it stays the one followed, even if a nearer
        face appears.
        """
        with self._lock:
            return self._main_face
