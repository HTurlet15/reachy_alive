"""The touch facts: what the touch detectors concluded, for anyone to read."""

import threading

from reachy_alive.perception.touch.touch_measurements import ANTENNA_SIDES


class TouchFacts:
    """What the robot feels through its antennas, as facts. Read it as `state.touch`.

    Times are never cleared: each says when that last happened. Whether an
    antenna is pushed now is is_antenna_pushed().
    """

    def __init__(self) -> None:
        """Start with neither antenna pushed."""
        self._lock = threading.Lock()
        self._antenna_pushed: dict[str, bool] = dict.fromkeys(ANTENNA_SIDES, False)
        self._last_antenna_push_started_at: dict[str, float | None] = dict.fromkeys(ANTENNA_SIDES)

    # Antenna pushes. Written by AntennaPushDetector.

    def record_antenna_push_started(self, side: str, at: float) -> None:
        """Record that a push on an antenna started at `at` (time.monotonic()).

        Args:
            side: "right" or "left", the robot's own sides.
            at: When the push started.
        """
        with self._lock:
            self._antenna_pushed[side] = True
            self._last_antenna_push_started_at[side] = at

    def record_antenna_push_ended(self, side: str) -> None:
        """Record that an antenna is no longer pushed.

        Args:
            side: "right" or "left", the robot's own sides.
        """
        with self._lock:
            self._antenna_pushed[side] = False

    def is_antenna_pushed(self, side: str) -> bool:
        """Return whether an antenna is pushed now.

        Args:
            side: "right" or "left", the robot's own sides.
        """
        with self._lock:
            return self._antenna_pushed[side]

    def last_antenna_push_started_at(self, side: str) -> float | None:
        """Return when the last push on an antenna started (time.monotonic()), or None if none yet.

        It stays once the push ends: is_antenna_pushed() says whether it goes on.

        Args:
            side: "right" or "left", the robot's own sides.
        """
        with self._lock:
            return self._last_antenna_push_started_at[side]
