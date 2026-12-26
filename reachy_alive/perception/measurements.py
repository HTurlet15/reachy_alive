"""Measurements: what every sense's measurements start with."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Measurements:
    """What a sense measured in one reading. Each sense's measurements extend it.

    Attributes:
        perceived_at: When the sense asked its sensor, on time.monotonic()'s
            clock. The facts recorded from these measurements are dated with it.
    """

    perceived_at: float
