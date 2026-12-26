"""The voice model: how much sound sounds like a voice, from Silero VAD, a small neural network."""

from pathlib import Path

import numpy as np
import onnxruntime

MODEL_PATH = Path(__file__).resolve().parents[2] / "assets" / "models" / "silero_vad.onnx"


class VoiceModel:
    """Hears sound in pieces of any length, and says how much it sounds like a voice.

    The model judges 512 samples (32 ms) at a time, back to back, and
    remembers what it heard before: each sample must reach it once, in order.
    """

    SAMPLE_RATE_HZ = 16_000
    CHUNK_SAMPLES = 512
    # Each chunk goes in after the last samples of the one before, as in Silero's
    # utils_vad.py (silero-vad 6.3). Without them, the model hears no voice at all.
    CONTEXT_SAMPLES = 64

    def __init__(self, session: onnxruntime.InferenceSession | None = None) -> None:
        """Load the model, and start having heard nothing.

        Args:
            session: The model to run; Silero's, loaded from its file, by
                default. Tests pass a fake one.
        """
        if session is None:
            options = onnxruntime.SessionOptions()
            # One thread, like Silero's own code: leave the other cores to the robot.
            options.intra_op_num_threads = 1
            options.inter_op_num_threads = 1
            session = onnxruntime.InferenceSession(str(MODEL_PATH), sess_options=options)
        self._session = session
        self.forget()

    def forget(self) -> None:
        """Forget what was heard: the next sound starts after a silence."""
        # The model's own memory, in the shape it asks for.
        self._model_state = np.zeros((2, 1, 128), np.float32)
        self._previous_chunk = np.zeros((1, self.CHUNK_SAMPLES), np.float32)
        # Samples heard, waiting to make a full chunk.
        self._waiting_samples = np.zeros(0, np.float32)
        self._latest_probability = 0.0

    def voice_probability(self, samples: np.ndarray) -> float:
        """Hear the next samples, and return how much the latest full chunk sounds like a voice.

        Args:
            samples: The next sound, any number of samples between -1 and 1,
                at 16,000 samples per second.

        Returns:
            From 0 (no voice) to 1 (a voice). Until a first full chunk, 0.
        """
        self._waiting_samples = np.concatenate([self._waiting_samples, samples.astype(np.float32)])
        while len(self._waiting_samples) >= self.CHUNK_SAMPLES:
            chunk = self._waiting_samples[: self.CHUNK_SAMPLES]
            self._waiting_samples = self._waiting_samples[self.CHUNK_SAMPLES :]
            self._latest_probability = self._probability_of(chunk)
        return self._latest_probability

    def _probability_of(self, chunk: np.ndarray) -> float:
        """Run the model on one chunk, right after the previous one, and return its probability."""
        # The model takes a batch of sounds, one per row: ours holds one.
        chunk_as_row = chunk.reshape(1, self.CHUNK_SAMPLES)
        context = self._previous_chunk[:, -self.CONTEXT_SAMPLES :]
        model_input = np.concatenate([context, chunk_as_row], axis=1)  # 64 + 512 samples
        # None asks for every output: the probability, and the new memory.
        probability, self._model_state = self._session.run(
            None,
            {
                "input": model_input,
                "state": self._model_state,
                "sr": np.array(self.SAMPLE_RATE_HZ, np.int64),
            },
        )
        self._previous_chunk = chunk_as_row
        return float(probability[0, 0])
