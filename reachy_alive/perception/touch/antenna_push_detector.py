"""Antenna pushes: someone pushing an antenna away from where it was sent."""

import logging
import math
from collections import deque

from reachy_alive.perception.detector import Detector, SchmittTrigger
from reachy_alive.perception.touch.touch_measurements import ANTENNA_SIDES, TouchMeasurements
from reachy_alive.state.robot_state import RobotSnapshot, RobotState
from reachy_alive.state.touch_facts import TouchFacts

logger = logging.getLogger(__name__)


class AntennaPushDetector(Detector):
    """Spots when someone pushes an antenna away from where it was sent.

    Where each antenna was sent comes from the robot's state: the last pose
    RobotController sent, with when it was sent. For each antenna, an
    ExpectedRange measures how far it stands outside where the motor's lag
    allows it to be, and a SchmittTrigger turns that
    gap into a push. While the robot moves itself, every push is forgotten,
    and so is the push of an antenna switched off from the page.
    """

    # A push starts once the gap reaches the higher threshold, and ends under
    # the lower one, so it doesn't flicker.
    START_GAP_DEG = 5.0
    END_GAP_DEG = 3.0
    # How late the motor may run behind the position commanded.
    MIN_DELAY_S = 0.05
    MAX_DELAY_S = 0.25

    def __init__(self, facts: TouchFacts, robot: RobotState) -> None:
        """Start tracking both antennas, with nothing remembered yet."""
        super().__init__(facts, robot)
        self._expected_ranges: dict[str, ExpectedRange] = {}
        self._push_triggers: dict[str, SchmittTrigger] = {}
        self.forget()

    def forget(self) -> None:
        """Forget every push: the sense can no longer tell whether an antenna is pushed."""
        for side in ANTENNA_SIDES:
            self._forget(side)

    def _forget(self, side: str) -> None:
        """Forget one antenna: no commanded position remembered, and no push, recorded as such."""
        self._expected_ranges[side] = ExpectedRange(
            min_delay_s=self.MIN_DELAY_S, max_delay_s=self.MAX_DELAY_S
        )
        self._push_triggers[side] = SchmittTrigger(
            on_threshold=self.START_GAP_DEG, off_threshold=self.END_GAP_DEG
        )
        self._facts.record_antenna_push_ended(side)

    def _detect(self, measurements: TouchMeasurements, robot: RobotSnapshot) -> None:
        """Track both antennas through one reading, and record whether each is pushed."""
        commanded_pose = robot.last_commanded_pose
        if commanded_pose is None:
            return  # nothing sent yet: where the antennas should be is unknown
        for side, commanded_rad, measured_rad in zip(
            ANTENNA_SIDES, commanded_pose.antennas_rad, measurements.measured_rad, strict=True
        ):
            if measured_rad is None:
                self._forget(side)  # switched off from the page: nothing to judge
                continue
            expected_range = self._expected_ranges[side]
            push_trigger = self._push_triggers[side]

            expected_range.remember_commanded(commanded_pose.at, float(commanded_rad))
            gap_deg = expected_range.gap_outside_deg(measurements.perceived_at, measured_rad)
            push_starts = push_trigger.would_turn_on(gap_deg)
            was_pushed = push_trigger.is_on()
            push_trigger.update(measurements.perceived_at, gap_deg)

            if push_starts:
                self._facts.record_antenna_push_started(side, measurements.perceived_at)
                logger.info("%s antenna pushed", side.capitalize())
            elif was_pushed and not push_trigger.is_on():
                self._facts.record_antenna_push_ended(side)

    def _on_disturbed(self, measurements: TouchMeasurements, robot: RobotSnapshot) -> None:
        """Forget every push: an antenna pushed before the robot moved may no longer be."""
        self.forget()


class ExpectedRange:
    """Where an antenna may be, given the positions it was commanded: the motor runs late.

    The motor reaches each commanded position late, by a delay that varies (stiff motor,
    jittery network). So the antenna is expected anywhere between the positions commanded
    sent min_delay_s and max_delay_s earlier. What counts is the gap outside
    that range: inside it, the motor's lag explains everything. A push in the
    direction the antenna already moves can hide in the range, up to about 5°
    while breathing.
    """

    def __init__(self, min_delay_s: float, max_delay_s: float) -> None:
        """Set how late the motor may run behind the position commanded.

        Args:
            min_delay_s: The shortest delay, in seconds.
            max_delay_s: The longest delay, in seconds.
        """
        self._min_delay_s = min_delay_s
        self._max_delay_s = max_delay_s
        # The positions commanded in the last moments, oldest first, as (sent_at,
        # position_rad): when each was sent, and where it sent the antenna.
        self._commanded_positions: deque[tuple[float, float]] = deque()

    def remember_commanded(self, sent_at: float, commanded_rad: float) -> None:
        """Remember where the antenna was sent at sent_at, and forget positions too old to matter.

        A position already remembered, read again before the next one was sent,
        is remembered once.

        Args:
            sent_at: When it was sent, in seconds, on a monotonic clock.
            commanded_rad: Where it was sent.
        """
        if self._commanded_positions and self._commanded_positions[-1][0] == sent_at:
            return
        self._commanded_positions.append((sent_at, commanded_rad))
        oldest_sent_at, _ = self._commanded_positions[0]
        while oldest_sent_at < sent_at - self._max_delay_s:
            self._commanded_positions.popleft()
            oldest_sent_at, _ = self._commanded_positions[0]

    def gap_outside_deg(self, measured_at: float, measured_rad: float) -> float:
        """Return how far outside the expected range the antenna is at measured_at, in degrees.

        It is 0 inside the range, and 0 until a position was commanded long enough ago
        to judge.

        Args:
            measured_at: When the antenna was measured, in seconds, on a monotonic clock.
            measured_rad: Where it was measured.
        """
        expected_positions_rad = [
            position_rad
            for sent_at, position_rad in self._commanded_positions
            if sent_at <= measured_at - self._min_delay_s
        ]
        if not expected_positions_rad:
            return 0.0  # nothing sent long enough ago to judge yet
        gap_rad = max(
            min(expected_positions_rad) - measured_rad,  # below the expected range
            measured_rad - max(expected_positions_rad),  # above it
            0.0,  # inside it
        )
        return math.degrees(gap_rad)
