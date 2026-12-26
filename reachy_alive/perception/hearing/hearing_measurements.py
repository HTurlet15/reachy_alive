"""The hearing measurements: what the hearing sense heard in one 20 ms frame of sound."""

from dataclasses import dataclass

from reachy_alive.perception.measurements import Measurements


@dataclass(frozen=True)
class HearingMeasurements(Measurements):
    """How loud one 20 ms frame of sound is, and how much it sounds like a voice.

    Attributes:
        time_listened_s: How long the sense has listened, by the end of the
            frame: the sound's own clock, 20 ms per frame even when the sound
            arrives late or bunched up. Track the sound with it.
        level_dbfs: How loud the frame is. 0 dBFS is the loudest sound the
            microphones can report.
        voice_probability: How much the sound sounds like a voice, from 0
            (no voice) to 1, by Silero VAD: its latest answer, on 32 ms of
            sound.
    """

    time_listened_s: float
    level_dbfs: float
    voice_probability: float
