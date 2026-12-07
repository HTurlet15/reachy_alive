"""The touch measurements: what the touch sense felt in one reading."""

from dataclasses import dataclass

from reachy_alive.perception.measurements import Measurements

# The antennas in the SDK's order, on the real robot.
ANTENNA_SIDES = ("right", "left")


@dataclass(frozen=True)
class TouchMeasurements(Measurements):
    """Where the antennas were sent, and where they are: what every touch detector reads.

    Attributes:
        targets_rad: Where RobotController last sent each antenna, in
            ANTENNA_SIDES order, in radians.
        measured_rad: Where each antenna is, measured, in the same order.
        antennas_enabled: Whether each antenna is felt, in the same order:
            the page can switch one off, such as a faulty one.
    """

    targets_rad: tuple[float, float]
    measured_rad: tuple[float, float]
    antennas_enabled: tuple[bool, bool]
