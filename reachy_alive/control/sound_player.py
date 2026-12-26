"""SoundPlayer: starts the robot's sounds in its own thread."""

import logging
import queue
import threading
from pathlib import Path

from reachy_mini import ReachyMini

logger = logging.getLogger(__name__)


class SoundPlayer:
    """Starts each sound it is handed, in its own thread, one after the other.

    The robot's play_sound() returns only once the sound has started, up to
    85 ms later (#82): the control loop would freeze that long.

    One thread for every sound, so play_sound() is never called twice at once:
    on the robot, each call replaces the previous one's audio pipeline.
    """

    def __init__(self, reachy_mini: ReachyMini, uploaded_names: dict[Path, str]) -> None:
        """Keep the robot, and where it finds each sound.

        Args:
            reachy_mini: Connected robot instance.
            uploaded_names: What the robot's play_sound() takes for each sound,
                as upload_sounds() made it.
        """
        self._reachy_mini = reachy_mini
        self._uploaded_names = uploaded_names
        # The sounds to start, in order; None tells the thread to stop.
        self._sounds_to_start: queue.Queue[Path | None] = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="SoundPlayer", daemon=True)

    def start(self) -> None:
        """Start the thread that plays the sounds."""
        self._thread.start()

    def play(self, sound: Path) -> None:
        """Have the robot start sound as soon as the thread can, without waiting."""
        self._sounds_to_start.put(sound)

    def stop(self) -> None:
        """Let the thread finish the sound it is starting, and wait for it one second at most."""
        self._sounds_to_start.put(None)
        self._thread.join(timeout=1.0)

    def _run(self) -> None:
        """Start each sound in the queue, until told to stop; skip one that fails."""
        while (sound := self._sounds_to_start.get()) is not None:
            try:
                self._reachy_mini.media.play_sound(self._uploaded_names[sound])
            except Exception:
                logger.exception("Could not play %s", sound.name)
