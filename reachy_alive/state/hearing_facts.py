"""The hearing facts: what the hearing detectors concluded, for anyone to read."""

import threading
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class HearingSnapshot:
    """What the robot hears, at one moment.

    Times are time.monotonic() readings, never cleared; None if it never happened.

    Attributes:
        last_sudden_noise_at: When the last sudden noise started.
        is_speaking: Whether someone speaks.
        last_speech_started_at: When the last speech started, even if it is over.
    """

    last_sudden_noise_at: float | None = None
    is_speaking: bool = False
    last_speech_started_at: float | None = None


class HearingFacts:
    """What the robot hears, as facts. Read it as `state.hearing`."""

    def __init__(self) -> None:
        """Start with no sudden noise heard, and nobody speaking."""
        self._lock = threading.Lock()
        self._snapshot = HearingSnapshot()

    def snapshot(self) -> HearingSnapshot:
        """Return what the robot hears now, frozen."""
        with self._lock:
            return self._snapshot

    # Sudden noises. Written by SuddenNoiseDetector.

    def record_sudden_noise(self, at: float) -> None:
        """Record a sudden noise that started at `at` (time.monotonic())."""
        with self._lock:
            self._snapshot = replace(self._snapshot, last_sudden_noise_at=at)

    # Speech. Written by SpeechDetector.

    def record_speech_started(self, at: float) -> None:
        """Record that someone started speaking at `at` (time.monotonic())."""
        with self._lock:
            self._snapshot = replace(self._snapshot, is_speaking=True, last_speech_started_at=at)

    def record_speech_ended(self) -> None:
        """Record that nobody speaks anymore."""
        with self._lock:
            self._snapshot = replace(self._snapshot, is_speaking=False)
