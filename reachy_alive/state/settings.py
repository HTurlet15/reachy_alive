"""The settings the app's page changes: the idle move interval, the senses switched off."""

import threading

DEFAULT_IDLE_MOVE_INTERVAL_RANGE_S = (20.0, 30.0)


class Settings:
    """The settings the app's page changes while the app runs.

    Written by the page's routes only; anyone may read them. Every read and
    write holds one private lock, so a reader never sees half an update.
    """

    def __init__(self) -> None:
        """Start with the default idle move interval, and every sense on."""
        self._lock = threading.Lock()
        self._idle_move_interval_range_s = DEFAULT_IDLE_MOVE_INTERVAL_RANGE_S
        self._disabled_senses: set[str] = set()

    def idle_move_interval_range_s(self) -> tuple[float, float]:
        """Return the (min, max) seconds to wait between two idle moves."""
        with self._lock:
            return self._idle_move_interval_range_s

    def set_idle_move_interval_range_s(self, min_s: float, max_s: float) -> None:
        """Replace the (min, max) seconds to wait between two idle moves.

        Args:
            min_s: Shortest wait, in seconds.
            max_s: Longest wait, in seconds.

        Raises:
            ValueError: If min_s is negative or greater than max_s.
        """
        if not 0.0 <= min_s <= max_s:
            raise ValueError(f"Invalid idle move interval: ({min_s}, {max_s})")
        with self._lock:
            self._idle_move_interval_range_s = (min_s, max_s)

    def is_sense_enabled(self, name: str) -> bool:
        """Return whether a sense should run: every sense does until the page switches it off.

        Args:
            name: A name from Sense.names(): a sense, such as "vision", or
                one of its parts, such as "touch.right".
        """
        with self._lock:
            return name not in self._disabled_senses

    def set_sense_enabled(self, name: str, enabled: bool) -> None:
        """Switch a sense on or off.

        Args:
            name: A name from Sense.names(): a sense, such as "vision", or
                one of its parts, such as "touch.right".
            enabled: False to switch it off, True to switch it back on.
        """
        with self._lock:
            if enabled:
                self._disabled_senses.discard(name)
            else:
                self._disabled_senses.add(name)
