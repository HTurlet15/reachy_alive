"""The touch sense: where the antennas are, against where they were sent, 50 times a second."""

from reachy_alive.perception.sense import Sense
from reachy_alive.perception.touch.touch_measurements import ANTENNA_SIDES, TouchMeasurements


class TouchSense(Sense):
    """Reads the antennas and describes each reading by its TouchMeasurements.

    Where the antennas were sent comes from the robot's state: the last pose
    RobotController sent.
    """

    NAME = "touch"
    # Each antenna is switched off on its own, such as a faulty one.
    PARTS = ANTENNA_SIDES
    # RobotController sends new targets 50 times a second.
    PERIOD_S = 0.02

    def _measure(
        self, perceived_at: float, robot_moving_itself: bool
    ) -> TouchMeasurements | None:
        """Describe where the antennas are, or return None if none was sent anywhere yet."""
        commanded_pose = self._robot.last_commanded_pose()
        if commanded_pose is None:
            return None  # nothing sent yet: where the antennas should be is unknown
        return TouchMeasurements(
            perceived_at=perceived_at,
            targets_rad=tuple(commanded_pose.antennas),
            measured_rad=tuple(self._reachy_mini.get_present_antenna_joint_positions()),
            robot_moving_itself=robot_moving_itself,
            antennas_enabled=tuple(
                self._settings.is_sense_enabled(name) for name in self.names()
            ),
        )
