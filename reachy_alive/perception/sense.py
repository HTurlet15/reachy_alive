"""Sense: the contract every sense follows, so that SenseManager can run any of them."""

from abc import ABC, abstractmethod

from reachy_mini import ReachyMini

from reachy_alive.state.settings import Settings


class Sense(ABC):
    """Reads one sensor and describes each reading by its measurements.

    SenseManager calls perceive every PERIOD_S until the app stops, and hands
    the measurements to the sense's detectors. While the page has the sense
    switched off, perceive isn't called. To write a sense, give it a NAME and
    write _measure: read the sensor, and describe what it gives as
    measurements. A sense never drives the robot, and knows nothing of its
    detectors.
    """

    # What the page calls the sense, to switch it off: "vision", for example.
    NAME: str
    # Parts of the sense the page switches off one by one, such as each antenna
    # of the touch sense. Without any, the sense is switched off as a whole.
    PARTS: tuple[str, ...] = ()

    # Time between two readings. 0: as fast as the sensor gives data.
    PERIOD_S = 0.0

    def __init__(self, reachy_mini: ReachyMini, settings: Settings) -> None:
        """Keep what the sense reads from.

        Args:
            reachy_mini: Connected robot instance, only read.
            settings: Where the sense learns whether the page switched it off.
        """
        self._reachy_mini = reachy_mini
        self._settings = settings

    def period_s(self) -> float:
        """Return the time until the next reading: PERIOD_S, unless the sense says otherwise."""
        return self.PERIOD_S

    def is_available(self) -> bool:
        """Return whether the sensor can be read at all. By default, it can."""
        return True

    def names(self) -> list[str]:
        """Return what the page can switch off: the sense, or each of its parts.

        A part is named after the sense: "touch.right" for the right antenna.
        """
        if not self.PARTS:
            return [self.NAME]
        return [f"{self.NAME}.{part}" for part in self.PARTS]

    def is_enabled(self) -> bool:
        """Return whether the sense should run: until the page switches it off, or all its parts."""
        settings = self._settings.snapshot()
        return any(settings.is_sense_enabled(name) for name in self.names())

    def perceive(self, now: float):
        """Return the measurements of one reading, or None if the sensor gave nothing new.

        Args:
            now: Time of the reading, in seconds, on time.monotonic()'s clock.
        """
        return self._measure(perceived_at=now)

    @abstractmethod
    def _measure(self, perceived_at: float):
        """Read the sensor, and return what it gives as measurements, or None if nothing new.

        Every sense writes it, and defines its measurements in its own folder:
        VisionMeasurements for the vision sense, for example. Only describes what
        the sensor gives: what it means is for the detectors to decide.

        Args:
            perceived_at: Time of the reading, to give the measurements: every fact a
                detector records from them is dated with it.
        """
