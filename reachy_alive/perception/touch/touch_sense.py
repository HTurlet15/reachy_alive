"""The touch sense: where the antennas are, 50 times a second."""

from reachy_alive.perception.sense import Sense
from reachy_alive.perception.touch.touch_measurements import ANTENNA_SIDES, TouchMeasurements


class TouchSense(Sense):
    """Reads the antennas and describes each reading by its TouchMeasurements."""

    NAME = "touch"
    # Each antenna is switched off on its own, such as a faulty one.
    PARTS = ANTENNA_SIDES
    # RobotController sends new targets 50 times a second.
    PERIOD_S = 0.02

    def _measure(self, perceived_at: float) -> TouchMeasurements:
        """Measure where each antenna is; an antenna switched off from the page isn't read."""
        measured_rad = self._reachy_mini.get_present_antenna_joint_positions()
        settings = self._settings.snapshot()
        return TouchMeasurements(
            perceived_at=perceived_at,
            measured_rad=tuple(
                float(position_rad) if settings.is_sense_enabled(name) else None
                for name, position_rad in zip(self.names(), measured_rad, strict=True)
            ),
        )
