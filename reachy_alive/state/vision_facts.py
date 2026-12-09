"""The vision facts: what the vision detectors concluded, for anyone to read."""

import threading
from dataclasses import dataclass, replace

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


@dataclass(frozen=True)
class VisionSnapshot:
    """What the robot sees, at one moment.

    Nothing is cleared: each time and the face's track say what last happened.

    Attributes:
        is_face_in_view: Whether a face is in view: between its appearance and its loss.
        last_face_appeared_at: When the last face to appear appeared
            (time.monotonic()), or None if none yet.
        last_face_loss_confirmed_at: When the detector was last sure a face
            had left (time.monotonic()), or None; at least DISAPPEAR_AFTER_S
            after the face was last seen.
        last_face_track: The track of the face last seen, or None if none
            yet, with its last position and speed. Its perceived_at is when a
            face was last seen. Once a face is in view, it stays the one
            tracked, even if a nearer face appears.
        last_image_at: When the last image the detector judged was taken
            (time.monotonic()), or None if none yet. Later than
            last_face_track's perceived_at: that image did not have the face.
    """

    is_face_in_view: bool = False
    last_face_appeared_at: float | None = None
    last_face_loss_confirmed_at: float | None = None
    last_face_track: FaceTrack | None = None
    last_image_at: float | None = None


class VisionFacts:
    """What the robot sees, as facts. Read it as `state.vision`.

    Each write builds a new VisionSnapshot under the lock, whole: a reader
    never sees a face that appeared without its track. snapshot() hands out
    the current one, which never changes afterwards.
    """

    def __init__(self) -> None:
        """Start with no face seen."""
        self._lock = threading.Lock()
        self._snapshot = VisionSnapshot()

    def snapshot(self) -> VisionSnapshot:
        """Return what the robot sees now, frozen."""
        with self._lock:
            return self._snapshot

    # Face presence. Written by FacePresenceDetector.

    def record_face_appeared(self, at: float, track: FaceTrack) -> None:
        """Record that a face appeared at `at` (time.monotonic()), and its track."""
        with self._lock:
            self._snapshot = replace(
                self._snapshot,
                is_face_in_view=True,
                last_face_appeared_at=at,
                last_face_track=track,
            )

    def record_face_seen(self, track: FaceTrack) -> None:
        """Record that the face in view was seen again, in the image taken at track.perceived_at."""
        with self._lock:
            self._snapshot = replace(self._snapshot, last_face_track=track)

    def record_face_lost(self, at: float) -> None:
        """Record that the face left the view, sure of it at `at` (time.monotonic())."""
        with self._lock:
            self._snapshot = replace(
                self._snapshot, is_face_in_view=False, last_face_loss_confirmed_at=at
            )

    def record_image_judged(self, at: float) -> None:
        """Record that the detector judged the image taken at `at` (time.monotonic()).

        Written after what the image showed, so a face seen in it is never
        read as missing from it.
        """
        with self._lock:
            self._snapshot = replace(self._snapshot, last_image_at=at)

    def record_face_out_of_view(self) -> None:
        """Record that no face is in view, none seen leaving: the sense stopped looking."""
        with self._lock:
            self._snapshot = replace(self._snapshot, is_face_in_view=False)
