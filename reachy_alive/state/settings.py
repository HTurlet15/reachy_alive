"""The settings the app's page changes: the idle move interval, the senses switched off."""

import threading
from dataclasses import dataclass, replace

DEFAULT_IDLE_MOVE_INTERVAL_RANGE_S = (20.0, 30.0)


@dataclass(frozen=True)
class SettingsSnapshot:
    """The settings the app's page changed, at one moment.

    Attributes:
        idle_move_interval_range_s: The (min, max) seconds to wait between two idle moves.
        disabled_senses: The names from Sense.names() switched off: a sense,
            such as "vision", or one of its parts, such as "touch.right".
    """

    idle_move_interval_range_s: tuple[float, float] = DEFAULT_IDLE_MOVE_INTERVAL_RANGE_S
    disabled_senses: frozenset[str] = frozenset()

    def is_sense_enabled(self, name: str) -> bool:
        """Return whether a sense should run: every sense does until the page switches it off.

        Args:
            name: A name from Sense.names().
        """
        return name not in self.disabled_senses


class Settings:
    """The settings the app's page changes while the app runs.

    Written by the page's routes only; anyone may read them. Each write
    builds a new SettingsSnapshot under the lock; snapshot() hands out the
    current one, which never changes afterwards.
    """

    def __init__(self) -> None:
        """Start with the default idle move interval, and every sense on."""
        self._lock = threading.Lock()
        self._snapshot = SettingsSnapshot()

    def snapshot(self) -> SettingsSnapshot:
        """Return the settings now, frozen."""
        with self._lock:
            return self._snapshot

    def idle_move_interval_range_s(self) -> tuple[float, float]:
        """Return the (min, max) seconds to wait between two idle moves."""
        return self.snapshot().idle_move_interval_range_s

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
            self._snapshot = replace(self._snapshot, idle_move_interval_range_s=(min_s, max_s))

    def is_sense_enabled(self, name: str) -> bool:
        """Return whether a sense should run (see SettingsSnapshot)."""
        return self.snapshot().is_sense_enabled(name)

    def set_sense_enabled(self, name: str, enabled: bool) -> None:
        """Switch a sense on or off.

        Args:
            name: A name from Sense.names(): a sense, such as "vision", or
                one of its parts, such as "touch.right".
            enabled: False to switch it off, True to switch it back on.
        """
        with self._lock:
            disabled = self._snapshot.disabled_senses
            disabled = disabled - {name} if enabled else disabled | {name}
            self._snapshot = replace(self._snapshot, disabled_senses=frozenset(disabled))
