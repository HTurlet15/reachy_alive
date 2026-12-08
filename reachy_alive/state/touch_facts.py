"""The touch facts: what the touch detectors concluded, for anyone to read."""

import threading
from dataclasses import dataclass, replace

from reachy_alive.perception.touch.touch_measurements import ANTENNA_SIDES


@dataclass(frozen=True)
class AntennaSnapshot:
    """What the robot feels through one antenna, at one moment.

    Attributes:
        is_pushed: Whether the antenna is pushed.
        last_push_started_at: When the last push started (time.monotonic()),
            or None if none yet. It stays once the push ends.
    """

    is_pushed: bool = False
    last_push_started_at: float | None = None


@dataclass(frozen=True)
class TouchSnapshot:
    """What the robot feels through its antennas, at one moment, one record per antenna.

    Attributes:
        right: The robot's right antenna.
        left: The robot's left antenna.
    """

    right: AntennaSnapshot = AntennaSnapshot()
    left: AntennaSnapshot = AntennaSnapshot()

    def antenna(self, side: str) -> AntennaSnapshot:
        """Return one antenna's record.

        Args:
            side: "right" or "left", the robot's own sides.

        Raises:
            ValueError: If side is neither.
        """
        if side not in ANTENNA_SIDES:
            raise ValueError(f"No antenna on the {side!r} side")
        return getattr(self, side)


class TouchFacts:
    """What the robot feels through its antennas, as facts. Read it as `state.touch`.

    Each write builds a new TouchSnapshot under the lock; snapshot() hands
    out the current one, which never changes afterwards.
    """

    def __init__(self) -> None:
        """Start with neither antenna pushed."""
        self._lock = threading.Lock()
        self._snapshot = TouchSnapshot()

    def snapshot(self) -> TouchSnapshot:
        """Return what the robot feels through its antennas now, frozen."""
        with self._lock:
            return self._snapshot

    # Antenna pushes. Written by AntennaPushDetector.

    def record_antenna_push_started(self, side: str, at: float) -> None:
        """Record that a push on an antenna started at `at` (time.monotonic()).

        Args:
            side: "right" or "left", the robot's own sides.
            at: When the push started.
        """
        with self._lock:
            antenna = replace(self._snapshot.antenna(side), is_pushed=True, last_push_started_at=at)
            self._snapshot = replace(self._snapshot, **{side: antenna})

    def record_antenna_push_ended(self, side: str) -> None:
        """Record that an antenna is no longer pushed.

        Args:
            side: "right" or "left", the robot's own sides.
        """
        with self._lock:
            antenna = replace(self._snapshot.antenna(side), is_pushed=False)
            self._snapshot = replace(self._snapshot, **{side: antenna})

    def is_antenna_pushed(self, side: str) -> bool:
        """Return whether an antenna is pushed now (see AntennaSnapshot)."""
        return self.snapshot().antenna(side).is_pushed

    def last_antenna_push_started_at(self, side: str) -> float | None:
        """Return when the last push on an antenna started (see AntennaSnapshot)."""
        return self.snapshot().antenna(side).last_push_started_at
