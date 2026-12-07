"""The hearing measurements: what the hearing sense heard in one 20 ms frame of sound."""

from dataclasses import dataclass

from reachy_alive.perception.measurements import Measurements


@dataclass(frozen=True)
class HearingMeasurements(Measurements):
    """How loud one 20 ms frame of sound is, and how much it sounds like a voice.

    Attributes:
        time_listened_s: How long the sense has listened, by the end of the
            frame, in seconds: the sound's own clock. It starts at 0 and
            only goes up, 20 ms per frame, even when chunks of sound arrive
            late or bunched up. Detectors that follow the sound over time
            follow this clock.
        level_dbfs: How loud the frame is. 0 dBFS is the loudest sound the
            microphones can report.
        voice_probability: How much the sound sounds like a voice, from 0
            (no voice) to 1, by Silero VAD. It judges 32 ms at a time: this
            is its latest answer, on sound that ends in this frame or up to
            32 ms before.
    """

    time_listened_s: float
    level_dbfs: float
    voice_probability: float
