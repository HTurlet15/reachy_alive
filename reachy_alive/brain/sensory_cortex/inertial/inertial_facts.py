"""The inertial facts: what the inertial detectors concluded, for anyone to read."""

import threading


class InertialFacts:
    """What the robot feels through its inertial unit, as facts.

    Read it as `shared_state.inertial`.
    """

    def __init__(self) -> None:
        """Start with no bump felt."""
        self._lock = threading.Lock()
        self._last_bump_at: float | None = None

    # Bumps. Written by BumpDetector.

    def record_bump(self, at: float) -> None:
        """Record a bump felt at `at` (time.monotonic())."""
        with self._lock:
            self._last_bump_at = at

    def last_bump_at(self) -> float | None:
        """Return when the last bump was felt (time.monotonic()), or None if none yet."""
        with self._lock:
            return self._last_bump_at
