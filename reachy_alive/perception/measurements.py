"""Measurements: what every sense's measurements start with."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Measurements:
    """What a sense measured in one reading. Each sense's measurements extend it.

    Measurements hold only what the sensor gave: what the robot itself was
    doing then is read from its state, by the detectors.

    Attributes:
        perceived_at: When the sense asked its sensor, on time.monotonic()'s
            clock: every fact a detector records from these measurements is
            dated with it.
    """

    perceived_at: float
