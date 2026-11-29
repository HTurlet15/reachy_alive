"""Plays the move it is given, one pose per tick, and breathes in between."""

from reachy_alive.brain.basal_ganglia.proposal import Proposal
from reachy_alive.brain.cerebellum.body_trajectory import BodyTrajectory
from reachy_alive.brain.cerebellum.breathing import get_breathing_pose
from reachy_alive.brain.cerebellum.head_trajectory import HeadTrajectory
from reachy_alive.brain.cerebellum.move_trajectory import MoveTrajectory
from reachy_alive.spinal_cord.commands import RobotCommand


class MotionGenerator:
    """Cuts the move it is given into one command per tick.

    It never chooses. It is handed the proposal the ActionSelector chose,
    with a move to start, on one tick only, like pressing play on a remote;
    the generator then keeps what is playing, and since when, until it ends. It
    is the only one to write what is playing; the ActionSelector only asks
    whether a move is playing.

    A move plays to its end, then eases back to neutral from where it
    ended; until both are over, a move is playing. In between, the robot breathes,
    and the generator keeps the breathing's clock: how long the robot has been
    breathing tells the IdleManager when an idle move is due.

    Everything plays where the head points. A move describes the head in the
    local frame, straight ahead and level; the head trajectory points each
    head pose where the head looks (left or right, up or down), and the body
    trajectory turns the body, so a yawn recorded facing the front is played
    toward whoever the robot looks at. A proposal with a LookAt gives the
    head a new target, which it reaches easing in and out; the body follows
    when the head goes far.
    """

    def __init__(self) -> None:
        """Start breathing, straight ahead and level."""
        # The move playing, then its way back; nothing while the robot breathes.
        self._move_trajectory = MoveTrajectory()
        # When the current stretch of breathing began; None until the next tick.
        self._breathing_started_at: float | None = None
        # Where the head points at each moment, and where it is going. Its
        # target is set only in _update_head_trajectory.
        self._head_trajectory = HeadTrajectory()
        # Where the body faces at each moment; it follows the head.
        self._body_trajectory = BodyTrajectory()

    def tick(self, now: float, proposal: Proposal | None) -> RobotCommand:
        """Return this tick's command: the current move, or breathing, where the head points.

        Args:
            now: This tick's time.monotonic() reading.
            proposal: An order for this tick only: the proposal the
                ActionSelector chose (a move to start, where to look, or
                both). None on most ticks: a move is still playing, or
                nothing was proposed.
        """
        self._update_head_trajectory(now, proposal)
        self._body_trajectory.follow_head(self._head_trajectory, now)
        self._update_move_trajectory(now, proposal)
        if not self._move_trajectory.is_playing(now):
            return self._breathing_tick(now)
        return self._move_tick(now)

    def _update_head_trajectory(self, now: float, proposal: Proposal | None) -> None:
        """Give the head a new target, if one was proposed."""
        look_at = proposal.look_at if proposal is not None else None
        if look_at is not None and self._head_trajectory.is_new_target(look_at):
            self._head_trajectory.set_target(look_at, now)

    def _update_move_trajectory(self, now: float, proposal: Proposal | None) -> None:
        """Start the move proposed, or let the move playing go on; a move restarts breathing."""
        if proposal is not None and proposal.move_to_start is not None:
            self._move_trajectory.start(proposal.move_to_start, now)
        else:
            self._move_trajectory.update(now)
        # Every move ends at neutral, where breathing starts.
        if self._move_trajectory.is_playing(now):
            self._breathing_started_at = None

    def is_move_playing(self, now: float) -> bool:
        """Return whether a move, or its way back to neutral, is still to play."""
        return self._move_trajectory.is_playing(now)

    def breathing_for_s(self, now: float) -> float:
        """Return how long the robot has been breathing: 0 on the tick a move ends."""
        if self._breathing_started_at is None:
            return 0.0
        return now - self._breathing_started_at

    def _breathing_tick(self, now: float) -> RobotCommand:
        """Return this tick of breathing, where the head points; a new stretch after a move."""
        if self._breathing_started_at is None:
            self._breathing_started_at = now
        head, antennas = get_breathing_pose(now - self._breathing_started_at)
        return RobotCommand(
            head=self._head_trajectory.local_to_world(head, now),
            antennas=antennas,
            body_yaw=self._body_trajectory.yaw_at(now),
        )

    def _move_tick(self, now: float) -> RobotCommand:
        """Return this tick of the move playing, where the head points, and the sounds due."""
        sounds = self._move_trajectory.take_sounds_due(now)
        head, antennas, body_yaw = self._move_trajectory.pose_at(now)
        return RobotCommand(
            head=self._head_trajectory.local_to_world(head, now),
            antennas=antennas,
            body_yaw=self._body_trajectory.yaw_at(now) + body_yaw,
            sounds=sounds,
            from_move=True,
        )
