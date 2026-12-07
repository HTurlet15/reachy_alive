"""The hearing facts: what the hearing detectors concluded, for anyone to read."""

import threading


class HearingFacts:
    """What the robot hears, as facts. Read it as `state.hearing`."""

    def __init__(self) -> None:
        """Start with no sudden noise heard, and nobody speaking."""
        self._lock = threading.Lock()
        self._last_sudden_noise_at: float | None = None
        self._speech_started_at: float | None = None

    # Sudden noises. Written by SuddenNoiseDetector.

    def record_sudden_noise(self, at: float) -> None:
        """Record a sudden noise that started at `at` (time.monotonic())."""
        with self._lock:
            self._last_sudden_noise_at = at

    def last_sudden_noise_at(self) -> float | None:
        """Return when the last sudden noise started (time.monotonic()), or None if none yet."""
        with self._lock:
            return self._last_sudden_noise_at

    # Speech. Written by SpeechDetector.

    def record_speech_started_at(self, started_at: float | None) -> None:
        """Record when the speech going on started (time.monotonic()), or None once it ends."""
        with self._lock:
            self._speech_started_at = started_at

    def speech_started_at(self) -> float | None:
        """Return when the speech going on started (time.monotonic()), or None if nobody speaks."""
        with self._lock:
            return self._speech_started_at
