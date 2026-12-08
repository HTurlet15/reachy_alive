"""The inertial facts: what the inertial detectors concluded, for anyone to read."""

import threading
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class InertialSnapshot:
    """What the robot feels through its inertial unit, at one moment.

    Attributes:
        last_bump_at: When the last bump was felt (time.monotonic()), or None if none yet.
    """

    last_bump_at: float | None = None


class InertialFacts:
    """What the robot feels through its inertial unit, as facts.

    Read it as `state.inertial`. Each write builds a new InertialSnapshot
    under the lock; snapshot() hands out the current one, which never
    changes afterwards.
    """

    def __init__(self) -> None:
        """Start with no bump felt."""
        self._lock = threading.Lock()
        self._snapshot = InertialSnapshot()

    def snapshot(self) -> InertialSnapshot:
        """Return what the robot feels through its inertial unit now, frozen."""
        with self._lock:
            return self._snapshot

    # Bumps. Written by BumpDetector.

    def record_bump(self, at: float) -> None:
        """Record a bump felt at `at` (time.monotonic())."""
        with self._lock:
            self._snapshot = replace(self._snapshot, last_bump_at=at)

    def last_bump_at(self) -> float | None:
        """Return when the last bump was felt (time.monotonic()), or None if none yet."""
        return self.snapshot().last_bump_at
