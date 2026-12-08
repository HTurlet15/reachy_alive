"""Bumps: a knock on the robot, or on its table, felt through the inertial unit."""

import logging
import math

from reachy_alive.perception.detector import Detector
from reachy_alive.perception.inertial.inertial_measurements import InertialMeasurements
from reachy_alive.state.inertial_facts import InertialFacts
from reachy_alive.state.robot_state import RobotSnapshot, RobotState

logger = logging.getLogger(__name__)


class BumpDetector(Detector):
    """Spots bumps: readings whose acceleration strays from gravity.

    The acceleration's norm doesn't depend on how the head is tilted. A bump
    makes the head ring for a few readings, so the readings right after it
    are ignored.
    """

    GRAVITY_M_S2 = 9.81
    # How far from gravity the acceleration must stray.
    THRESHOLD_M_S2 = 2.5
    # How long readings are ignored after a bump, while the head rings.
    REFRACTORY_S = 0.3

    def __init__(self, facts: InertialFacts, robot: RobotState) -> None:
        """Start with no bump to wait out."""
        super().__init__(facts, robot)
        self.forget()

    def forget(self) -> None:
        """Forget the bump being waited out. The last bump stays: it still happened."""
        self._refractory_ends_at = -math.inf

    def _detect(self, measurements: InertialMeasurements, robot: RobotSnapshot) -> None:
        """Record a bump if one starts on this reading."""
        head_still_rings = measurements.perceived_at < self._refractory_ends_at
        acceleration_norm_m_s2 = math.hypot(*measurements.acceleration_m_s2)
        strays_from_gravity = abs(acceleration_norm_m_s2 - self.GRAVITY_M_S2) >= self.THRESHOLD_M_S2
        if strays_from_gravity and not head_still_rings:
            self._refractory_ends_at = measurements.perceived_at + self.REFRACTORY_S
            self._facts.record_bump(measurements.perceived_at)
            logger.info("Bump")
