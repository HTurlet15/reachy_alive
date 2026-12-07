"""The body's trajectory: where it faces at each moment, following the head when it turns far."""

import numpy as np

from reachy_alive.control.head_trajectory import HeadTrajectory
from reachy_alive.control.turn import Turn


class BodyTrajectory:
    """Where the body faces at each moment, left or right of the robot's front.

    It never moves anything, and it is never ordered: it follows the head.
    When the head's target is beyond the dead zone from the body, the body
    starts turning there, more slowly than the head, so the head leads; a
    glance turns the head alone. The body only turns: it never tilts.
    """

    # A head target beyond the dead zone brings the body along, this many
    # times slower than the head. Checked on the robot in the face-tracking spike.
    FOLLOW_DEAD_ZONE_DEG = 30.0
    SLOWER_THAN_HEAD = 1.5

    def __init__(self) -> None:
        """Start facing the robot's front."""
        self._yaw_turn = Turn(from_rad=0.0, to_rad=0.0, started_at=0.0, duration_s=0.0)

    def follow_head(self, head_trajectory: HeadTrajectory, now: float) -> None:
        """Start turning where the head goes, if it goes beyond the dead zone."""
        head_target_world_rad = head_trajectory.target_yaw_world_rad()
        head_target_from_body_rad = head_target_world_rad - self.yaw_world_rad_at(now)
        head_target_beyond_dead_zone = abs(head_target_from_body_rad) > np.deg2rad(
            self.FOLLOW_DEAD_ZONE_DEG
        )
        if head_target_beyond_dead_zone and self._yaw_turn.to_rad != head_target_world_rad:
            self._yaw_turn = Turn(
                from_rad=self.yaw_world_rad_at(now),
                to_rad=head_target_world_rad,
                started_at=now,
                duration_s=head_trajectory.time_to_target_s() * self.SLOWER_THAN_HEAD,
                from_speed_rad_s=self._yaw_turn.speed_at(now),
            )

    def yaw_world_rad_at(self, now: float) -> float:
        """Return where the body faces at now, left of the robot's front, in radians."""
        return self._yaw_turn.angle_at(now)
