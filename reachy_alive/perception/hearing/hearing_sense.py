"""The hearing sense: how loud the sound is, and how much it sounds like a voice."""

import math
import time

import numpy as np
from reachy_mini import ReachyMini

from reachy_alive.perception.hearing.hearing_measurements import HearingMeasurements
from reachy_alive.perception.hearing.voice_model import VoiceModel
from reachy_alive.perception.sense import Sense
from reachy_alive.state.settings import Settings

# Given to silence: a level in decibels has no value at zero.
SILENCE_DBFS = -100.0


class HearingSense(Sense):
    """Listens to the microphones and describes each frame of sound by its HearingMeasurements.

    The SDK queues sound in chunks of any length. The sense pours them into its
    buffer, and cuts it into frames of 20 ms.
    """

    NAME = "hearing"
    # Waiting for the next chunk paces the sense: this only stops it spinning without sound.
    PERIOD_S = 0.005
    FRAME_S = 0.02
    # A chunk that took less than this was waiting in the queue: it is old sound.
    QUEUED_CHUNK_S = 0.005
    # Dropping old sound never takes longer: the sense would sit deaf.
    MAX_DROP_S = 1.0
    # A longer gap between two readings means the page had switched hearing off.
    SWITCHED_OFF_GAP_S = 0.5

    def __init__(
        self,
        reachy_mini: ReachyMini,
        settings: Settings,
        voice_model: VoiceModel | None = None,
    ) -> None:
        """Size the frames from the microphones' sample rate, and load the voice model.

        Args:
            reachy_mini: Connected robot instance, only listened to.
            settings: Where the sense learns whether the page switched it off.
            voice_model: Says how much the sound sounds like a voice; Silero's,
                by default. Tests pass a fake one.
        """
        super().__init__(reachy_mini, settings)
        self._voice_model = voice_model or VoiceModel()
        self._sample_rate_hz = reachy_mini.media.get_input_audio_samplerate()
        self._samples_per_frame = round(self._sample_rate_hz * self.FRAME_S)
        self._sample_buffer = np.zeros(0)
        # The sound's own clock, never reset: chunks can arrive late, the sound itself can't.
        self._time_listened_s = 0.0
        self._last_read_at: float | None = None  # None until the first reading

    def is_available(self) -> bool:
        """Return whether the robot has microphones: without any, the sample rate isn't positive."""
        return self._sample_rate_hz > 0

    def _measure(
        self, perceived_at: float
    ) -> HearingMeasurements | None:
        """Describe the next frame of sound, or return None if no full frame came yet.

        The first reading starts the recording. Sound left over from before
        hearing was switched off is dropped: read now, it would be dated now.
        """
        if self._last_read_at is None:
            self._reachy_mini.media.start_recording()
        elif perceived_at - self._last_read_at > self.SWITCHED_OFF_GAP_S:
            self._drop_old_sound()
        self._last_read_at = perceived_at

        if not self._has_full_frame():
            self._take_sdk_chunk()
        if not self._has_full_frame():
            return None  # not enough sound yet

        frame = self._take_frame()
        self._time_listened_s += self.FRAME_S
        return HearingMeasurements(
            perceived_at=perceived_at,
            time_listened_s=self._time_listened_s,
            level_dbfs=self.loudness_dbfs(frame),
            voice_probability=self._voice_model.voice_probability(frame),
        )

    def _drop_old_sound(self) -> None:
        """Drop the samples in the buffer, and the chunks the SDK queued meanwhile."""
        self._sample_buffer = np.zeros(0)
        self._voice_model.forget()
        give_up_at = time.monotonic() + self.MAX_DROP_S
        while time.monotonic() < give_up_at:
            asked_at = time.monotonic()
            sdk_chunk = self._reachy_mini.media.get_audio_sample()
            if sdk_chunk is None or time.monotonic() - asked_at > self.QUEUED_CHUNK_S:
                return  # no sound, or one we waited for: the queue is empty

    def _has_full_frame(self) -> bool:
        """Return whether the buffer holds a full frame."""
        return len(self._sample_buffer) >= self._samples_per_frame

    def _take_sdk_chunk(self) -> None:
        """Take the next SDK chunk, if any, and pour its samples into the buffer."""
        sdk_chunk = self._reachy_mini.media.get_audio_sample()  # waits up to 20 ms for sound
        if sdk_chunk is None:
            return
        # Loudness doesn't need stereo: the two microphones are averaged.
        mono_samples = sdk_chunk.mean(axis=1) if sdk_chunk.ndim == 2 else sdk_chunk
        self._sample_buffer = np.concatenate([self._sample_buffer, mono_samples])

    def _take_frame(self) -> np.ndarray:
        """Take the oldest full frame out of the buffer."""
        frame = self._sample_buffer[: self._samples_per_frame]
        self._sample_buffer = self._sample_buffer[self._samples_per_frame :]
        return frame

    @staticmethod
    def loudness_dbfs(samples: np.ndarray) -> float:
        """Return how loud a frame of sound is, in dBFS.

        Args:
            samples: Sound samples between -1 and 1, any shape.
        """
        if samples.size == 0:
            return SILENCE_DBFS
        mean_square = float(np.mean(np.square(samples)))
        root_mean_square = math.sqrt(mean_square)
        if root_mean_square == 0.0:
            return SILENCE_DBFS
        level_dbfs = 20 * math.log10(root_mean_square)
        return max(level_dbfs, SILENCE_DBFS)
