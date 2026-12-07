"""The touch facts: what the touch detectors concluded, for anyone to read."""

import threading

from reachy_alive.perception.touch.touch_measurements import ANTENNA_SIDES


class TouchFacts:
    """What the robot feels through its antennas, as facts. Read it as `state.touch`."""

    def __init__(self) -> None:
        """Start with neither antenna pushed."""
        self._lock = threading.Lock()
        self._antenna_push_started_at: dict[str, float | None] = dict.fromkeys(ANTENNA_SIDES)

    # Antenna pushes. Written by AntennaPushDetector.

    def record_antenna_push_started_at(self, side: str, started_at: float | None) -> None:
        """Record when the push on an antenna started (time.monotonic()), or None once it ends.

        Args:
            side: "right" or "left", the robot's own sides.
            started_at: When the push started, or None.
        """
        with self._lock:
            self._antenna_push_started_at[side] = started_at

    def antenna_push_started_at(self, side: str) -> float | None:
        """Return when the push on an antenna started (time.monotonic()), or None if none is on.

        Args:
            side: "right" or "left", the robot's own sides.
        """
        with self._lock:
            return self._antenna_push_started_at[side]
