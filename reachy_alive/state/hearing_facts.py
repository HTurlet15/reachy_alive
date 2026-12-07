"""The hearing facts: what the hearing detectors concluded, for anyone to read."""

import threading


class HearingFacts:
    """What the robot hears, as facts. Read it as `state.hearing`.

    Times are never cleared: each says when that last happened. Whether
    someone speaks now is is_speaking().
    """

    def __init__(self) -> None:
        """Start with no sudden noise heard, and nobody speaking."""
        self._lock = threading.Lock()
        self._last_sudden_noise_at: float | None = None
        self._speaking = False
        self._last_speech_started_at: float | None = None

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

    def record_speech_started(self, at: float) -> None:
        """Record that someone started speaking at `at` (time.monotonic())."""
        with self._lock:
            self._speaking = True
            self._last_speech_started_at = at

    def record_speech_ended(self) -> None:
        """Record that nobody speaks anymore."""
        with self._lock:
            self._speaking = False

    def is_speaking(self) -> bool:
        """Return whether someone speaks now."""
        with self._lock:
            return self._speaking

    def last_speech_started_at(self) -> float | None:
        """Return when the last speech started (time.monotonic()), or None if none yet.

        It stays once the speech ends: is_speaking() says whether it goes on.
        """
        with self._lock:
            return self._last_speech_started_at
