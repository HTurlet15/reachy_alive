"""The touch measurements: what the touch sense felt in one reading."""

from dataclasses import dataclass

from reachy_alive.perception.measurements import Measurements

# The antennas in the SDK's order, on the real robot.
ANTENNA_SIDES = ("right", "left")


@dataclass(frozen=True)
class TouchMeasurements(Measurements):
    """Where the antennas are: what every touch detector reads.

    Attributes:
        measured_rad: Where each antenna is, in ANTENNA_SIDES order, in
            radians; None for an antenna switched off from the page, which
            isn't read.
    """

    measured_rad: tuple[float | None, float | None]
