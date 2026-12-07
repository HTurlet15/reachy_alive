"""The vision facts: what the vision detectors concluded, for anyone to read."""

import threading
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class FaceTrack:
    """A face tracked over several images: where it is, and how fast it moves.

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
    sees a face that appeared without its position. Times are never cleared:
    each says when that last happened. Whether a face is in view now is
    is_face_in_view().
    """

    def __init__(self) -> None:
        """Start with no face seen."""
        self._lock = threading.Lock()
        self._face_in_view = False
        self._face_appeared_at: float | None = None
        self._last_face_seen_at: float | None = None
        self._face_loss_confirmed_at: float | None = None
        self._main_face: FaceTrack | None = None

    # Face presence. Written by FacePresenceDetector.

    def record_face_appeared(self, at: float, face: FaceTrack) -> None:
        """Record that a face appeared at `at` (time.monotonic()), and where it is."""
        with self._lock:
            self._face_in_view = True
            self._face_appeared_at = at
            self._last_face_seen_at = face.perceived_at
            self._main_face = face

    def record_main_face(self, face: FaceTrack) -> None:
        """Record where the face in view is now, and that it was seen then."""
        with self._lock:
            self._last_face_seen_at = face.perceived_at
            self._main_face = face

    def record_face_lost(self, at: float, last_seen_at: float) -> None:
        """Record that the face left the view: sure of it at `at`, last seen at last_seen_at.

        Both are time.monotonic() readings.
        """
        with self._lock:
            self._face_in_view = False
            self._last_face_seen_at = last_seen_at
            self._face_loss_confirmed_at = at
            self._main_face = None

    def forget_face(self) -> None:
        """Forget the face in view without recording that it left: the robot stopped looking."""
        with self._lock:
            self._face_in_view = False
            self._main_face = None

    def is_face_in_view(self) -> bool:
        """Return whether a face is in view now: between its appearance and its loss."""
        with self._lock:
            return self._face_in_view

    def face_appeared_at(self) -> float | None:
        """Return when the last face to appear appeared (time.monotonic()), or None if none yet.

        It stays once the face leaves: is_face_in_view() says whether it is still there.
        """
        with self._lock:
            return self._face_appeared_at

    def last_face_seen_at(self) -> float | None:
        """Return when a face was last seen (time.monotonic()), or None if none yet.

        While a face is in view, the image it was last seen in.
        """
        with self._lock:
            return self._last_face_seen_at

    def face_loss_confirmed_at(self) -> float | None:
        """Return when the detector was sure the last face to leave had left (time.monotonic()).

        None until a face has left. At least DISAPPEAR_AFTER_S after
        last_face_seen_at().
        """
        with self._lock:
            return self._face_loss_confirmed_at

    def main_face(self) -> FaceTrack | None:
        """Return the face tracked, or None if none is in view.

        Once a face is in view, it stays the one tracked, even if a nearer
        face appears.
        """
        with self._lock:
            return self._main_face
