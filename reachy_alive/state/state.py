"""What the robot knows now, in one box: the senses' facts, its own state, the settings.

Every part works the same way: each write builds a new snapshot under the
part's own lock, and snapshot() hands out the current one, which never changes.
"""

from dataclasses import dataclass

from reachy_alive.state.hearing_facts import HearingFacts, HearingSnapshot
from reachy_alive.state.inertial_facts import InertialFacts, InertialSnapshot
from reachy_alive.state.robot_state import RobotSnapshot, RobotState
from reachy_alive.state.settings import Settings, SettingsSnapshot
from reachy_alive.state.touch_facts import TouchFacts, TouchSnapshot
from reachy_alive.state.vision_facts import VisionFacts, VisionSnapshot


@dataclass(frozen=True)
class StateSnapshot:
    """What the robot knows at one moment, frozen: one snapshot per part of State."""

    vision: VisionSnapshot
    hearing: HearingSnapshot
    touch: TouchSnapshot
    inertial: InertialSnapshot
    robot: RobotSnapshot
    settings: SettingsSnapshot


class State:
    """What the robot knows now, one part per writer.

    It holds facts, never orders: those are Proposals.

    Attributes:
        vision: What the robot sees. Written by the vision detectors.
        hearing: What the robot hears. Written by the hearing detectors.
        touch: What the robot feels through its antennas. Written by the touch detectors.
        inertial: What the robot feels through its inertial unit. Written by its detectors.
        robot: What the robot is doing itself. Written by RobotController.
        settings: What the app's page set. Written by its routes.
    """

    def __init__(self) -> None:
        """Start with nothing known yet: no fact, no move, no pose sent, default settings."""
        self.vision = VisionFacts()
        self.hearing = HearingFacts()
        self.touch = TouchFacts()
        self.inertial = InertialFacts()
        self.robot = RobotState()
        self.settings = Settings()

    def snapshot(self) -> StateSnapshot:
        """Return what the robot knows now, frozen; the parts are read a few microseconds apart."""
        return StateSnapshot(
            vision=self.vision.snapshot(),
            hearing=self.hearing.snapshot(),
            touch=self.touch.snapshot(),
            inertial=self.inertial.snapshot(),
            robot=self.robot.snapshot(),
            settings=self.settings.snapshot(),
        )
