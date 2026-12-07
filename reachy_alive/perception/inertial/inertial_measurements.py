"""The inertial measurements: what the inertial sense felt in one reading."""

from dataclasses import dataclass

from reachy_alive.perception.measurements import Measurements


@dataclass(frozen=True)
class InertialMeasurements(Measurements):
    """What the inertial unit felt in one reading: what every inertial detector reads.

    Attributes:
        accelerometer: (x, y, z) acceleration, in m/s², gravity included.
    """

    accelerometer: tuple[float, float, float]
