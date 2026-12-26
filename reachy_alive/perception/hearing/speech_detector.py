"""Speech: someone speaking near the robot, from how much the sound sounds like a voice."""

import logging

from reachy_alive.perception.detector import Detector
from reachy_alive.perception.hearing.hearing_measurements import HearingMeasurements
from reachy_alive.state.hearing_facts import HearingFacts
from reachy_alive.state.robot_state import RobotSnapshot, RobotState

logger = logging.getLogger(__name__)


class SpeechDetector(Detector):
    """Turns the voice probability into speech that starts and ends: Silero's own recipe.

    Speech starts on the first frame where the voice is clear, and ends once it
    has been gone for END_AFTER_S. Same thresholds as Silero's VADIterator
    (silero-vad 6.3); the time to end is ours.
    """

    # At or above this, the voice is clear: speech starts, or goes on.
    START_PROBABILITY = 0.5
    # Under this, the voice is gone. In between, it is unsure: nothing changes.
    END_PROBABILITY = 0.35
    # Silero's 0.1 s cuts continuous talk into more pieces: 39 against 29, on recordings.
    END_AFTER_S = 0.3

    def __init__(self, facts: HearingFacts, robot: RobotState) -> None:
        """Start hearing nobody."""
        super().__init__(facts, robot)
        self.forget()

    def forget(self) -> None:
        """Forget the speech going on, and record that it ended."""
        self._speaking = False
        # While speaking: the frame where the voice went, until it comes back.
        self._voice_gone_frame: HearingMeasurements | None = None
        self._facts.record_speech_ended()

    def _detect(self, measurements: HearingMeasurements, robot: RobotSnapshot) -> None:
        """Track the voice probability through one frame, and record speech that starts or ends."""
        if self._speaking:
            self._wait_for_silence(measurements)
        else:
            self._wait_for_speech(measurements)

    def _wait_for_speech(self, measurements: HearingMeasurements) -> None:
        """Start speech on the first frame where the voice is clear."""
        voice_clear = measurements.voice_probability >= self.START_PROBABILITY
        if voice_clear:
            self._speaking = True
            self._facts.record_speech_started(measurements.perceived_at)
            logger.info("Someone is speaking")

    def _wait_for_silence(self, measurements: HearingMeasurements) -> None:
        """End speech once the voice has been gone for END_AFTER_S."""
        voice_clear = measurements.voice_probability >= self.START_PROBABILITY
        voice_gone = measurements.voice_probability < self.END_PROBABILITY

        # 1. The voice is clear: speech goes on, even after a short dip.
        if voice_clear:
            self._voice_gone_frame = None
            return

        # 2. The voice just went: remember the frame, and wait.
        if voice_gone and self._voice_gone_frame is None:
            self._voice_gone_frame = measurements

        # 3. The voice has been gone long enough: speech ended.
        if self._voice_gone_frame is None:
            return  # neither clear nor gone, and it never went: still speaking
        gone_for_s = measurements.time_listened_s - self._voice_gone_frame.time_listened_s
        if gone_for_s >= self.END_AFTER_S:
            self._facts.record_speech_ended()
            self._speaking = False
            self._voice_gone_frame = None
            logger.info("Speech ended")
