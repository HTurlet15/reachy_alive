"""The inertial sense: what the inertial unit feels, 50 times a second."""

import logging

from reachy_mini import ReachyMini

from reachy_alive.perception.inertial.inertial_measurements import InertialMeasurements
from reachy_alive.perception.sense import Sense
from reachy_alive.state.robot_state import RobotState
from reachy_alive.state.settings import Settings

logger = logging.getLogger(__name__)


class InertialSense(Sense):
    """Reads the inertial unit and describes each reading by its InertialMeasurements.

    It counts as available even in simulation: the SDK gives no data until
    the first reading, so it can't tell yet.
    """

    NAME = "inertial"
    # The SDK refreshes the inertial unit 50 times a second, untimed: reading twice as often
    # misses no sample, and BumpDetector.REFRACTORY_S absorbs a sample read twice.
    PERIOD_S = 0.01

    def __init__(self, reachy_mini: ReachyMini, robot: RobotState, settings: Settings) -> None:
        """Keep what the sense reads from, with no missing data reported yet."""
        super().__init__(reachy_mini, robot, settings)
        self._reported_missing_data = False

    def _measure(
        self, perceived_at: float, robot_moving_itself: bool
    ) -> InertialMeasurements | None:
        """Describe the latest reading, or return None if the inertial unit gives none."""
        reading = self._reachy_mini.imu
        if reading is None:
            if not self._reported_missing_data:
                logger.info("No inertial unit data: nothing will be felt")
                self._reported_missing_data = True
            return None
        return InertialMeasurements(
            perceived_at=perceived_at,
            accelerometer=tuple(reading["accelerometer"]),
            robot_moving_itself=robot_moving_itself,
        )
