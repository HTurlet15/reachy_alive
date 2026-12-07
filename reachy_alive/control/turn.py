"""A turn from one angle to another: slow, fast, then slow."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Turn:
    """A turn of one axis toward an angle, easing out along a min-jerk curve.

    From a standstill it eases in too: the SDK's min-jerk curve. A turn can
    also start already moving, at from_speed_rad_s, when a new target comes
    mid-turn: it then bends toward the new target instead of stopping first,
    and still arrives still. One fifth-degree polynomial covers both.

    Attributes:
        from_rad: Where the turn starts, in radians: left of the robot's front
            for a yaw, below level for a pitch.
        to_rad: Where it ends.
        started_at: When it started: a time.monotonic() reading.
        duration_s: How long it takes; 0 turns at once.
        from_speed_rad_s: How fast it is already turning when it starts.
    """

    from_rad: float
    to_rad: float
    started_at: float
    duration_s: float
    from_speed_rad_s: float = 0.0

    def angle_at(self, now: float) -> float:
        """Return where the turn is at now; once it is over, where it ends."""
        if self.duration_s <= 0.0:
            return self.to_rad
        # A tick rarely lands on the end.
        s = min(max((now - self.started_at) / self.duration_s, 0.0), 1.0)
        to_target = (10 * s**3 - 15 * s**4 + 6 * s**5) * (self.to_rad - self.from_rad)
        from_speed = (s - 6 * s**3 + 8 * s**4 - 3 * s**5) * self.from_speed_rad_s * self.duration_s
        return self.from_rad + to_target + from_speed

    def speed_at(self, now: float) -> float:
        """Return how fast the turn goes at now, in radians per second; 0 once it is over."""
        if self.duration_s <= 0.0:
            return 0.0
        s = min(max((now - self.started_at) / self.duration_s, 0.0), 1.0)
        to_target = (30 * s**2 - 60 * s**3 + 30 * s**4) * (self.to_rad - self.from_rad)
        from_speed = (1 - 18 * s**2 + 32 * s**3 - 15 * s**4) * self.from_speed_rad_s
        return to_target / self.duration_s + from_speed
