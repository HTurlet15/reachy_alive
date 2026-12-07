"""What the robot knows now, in one box: the senses' facts, its own state, the settings."""

from reachy_alive.state.hearing_facts import HearingFacts
from reachy_alive.state.inertial_facts import InertialFacts
from reachy_alive.state.robot_state import RobotState
from reachy_alive.state.settings import Settings
from reachy_alive.state.touch_facts import TouchFacts
from reachy_alive.state.vision_facts import VisionFacts


class State:
    """What the robot knows now, one part per writer.

    main.py builds it and hands each component only the parts it reads or
    writes. It holds facts, never orders: a module that wants something done
    hands over a command instead (see reachy_alive.control.commands). Each
    part has its own lock.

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
