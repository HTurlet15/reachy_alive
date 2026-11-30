"""The touch facts: what the touch detectors concluded, for anyone to read."""

import threading

from reachy_alive.brain.sensory_cortex.touch.touch_features import ANTENNA_SIDES


class TouchFacts:
    """What the robot feels through its antennas, as facts. Read it as `shared_state.touch`."""

    def __init__(self) -> None:
        """Start with neither antenna pushed."""
        self._lock = threading.Lock()
        self._antenna_pushed_since: dict[str, float | None] = dict.fromkeys(ANTENNA_SIDES)

    # Antenna pushes. Written by AntennaPushDetector.

    def record_antenna_pushed_since(self, side: str, since: float | None) -> None:
        """Record since when an antenna is pushed (time.monotonic()), or None once it isn't.

        Args:
            side: "right" or "left", the robot's own sides.
            since: When the push started, or None.
        """
        with self._lock:
            self._antenna_pushed_since[side] = since

    def antenna_pushed_since(self, side: str) -> float | None:
        """Return since when an antenna is pushed (time.monotonic()), or None if it isn't.

        Args:
            side: "right" or "left", the robot's own sides.
        """
        with self._lock:
            return self._antenna_pushed_since[side]
