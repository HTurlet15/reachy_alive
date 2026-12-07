"""Turns the proposals chosen into trajectories, and one command per tick."""

from reachy_alive.control.body_trajectory import BodyTrajectory
from reachy_alive.control.breathing import get_breathing_pose
from reachy_alive.control.commands import RobotCommand
from reachy_alive.control.head_trajectory import HeadTrajectory
from reachy_alive.control.move_trajectory import MoveTrajectory
from reachy_alive.decision.proposal import Proposal


class MotionGenerator:
    """Turns the proposals chosen into trajectories, and reads one command per tick from them.

    It never chooses. Each proposal the ActionSelector chose is an order for
    one tick only, like a cassette put into a player: each order goes to its
    trajectory, which then follows it on its own. Each tick, every
    trajectory is brought to now, the orders first, then time; then the
    command is read from them:

    - the move trajectory: the move playing, then its way back to neutral;
    - breathing, while no move plays, from its own clock;
    - the head trajectory: where the head points; every pose is pointed there;
    - the body trajectory: where the body faces; it follows the head when it
      goes far.

    A move describes the head as an offset, written as if looking straight
    ahead, so a yawn recorded facing the front is played toward whoever the
    robot looks at. The ActionSelector only asks whether a move is playing, and
    how long the robot has been breathing.
    """

    def __init__(self) -> None:
        """Start breathing, straight ahead and level."""
        # The move playing, then its way back; nothing while the robot breathes.
        self._move_trajectory = MoveTrajectory()
        # When the current stretch of breathing began; None while a move plays.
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
        self._update_trajectories(now, proposal)
        return self._command_at(now)

    def is_move_playing(self, now: float) -> bool:
        """Return whether a move, or its way back to neutral, is still to play.

        Exact at now: the ActionSelector asks it to know whether it may choose.
        Not RobotState.is_move_playing, which the senses read: that one is
        recorded as each pose is sent, one tick later, and counts waking up
        and going to sleep as moves too.
        """
        return self._move_trajectory.is_playing(now)

    def breathing_for_s(self, now: float) -> float:
        """Return how long the robot has been breathing: 0 on the tick a move ends."""
        if self._breathing_started_at is None:
            return 0.0
        return now - self._breathing_started_at

    def _update_trajectories(self, now: float, proposal: Proposal | None) -> None:
        """Bring each trajectory to now: the orders proposed first, then time."""
        self._update_head_trajectory(now, proposal)
        self._body_trajectory.follow_head(self._head_trajectory, now)
        self._update_move_trajectory(now, proposal)
        self._update_breathing_clock(now)

    def _update_head_trajectory(self, now: float, proposal: Proposal | None) -> None:
        """Give the head a new target, if one was proposed."""
        look_at = proposal.look_at if proposal is not None else None
        if look_at is not None and self._head_trajectory.is_new_target(look_at):
            self._head_trajectory.set_target(look_at, now)

    def _update_move_trajectory(self, now: float, proposal: Proposal | None) -> None:
        """Start the move proposed, if any, then bring the move playing to now."""
        if proposal is not None and proposal.move_to_start is not None:
            self._move_trajectory.start(proposal.move_to_start, now)
        self._move_trajectory.update(now)

    def _update_breathing_clock(self, now: float) -> None:
        """Start a new stretch of breathing once no move plays; none while one does."""
        if self._move_trajectory.is_playing(now):
            self._breathing_started_at = None
        elif self._breathing_started_at is None:
            # Every move ends at neutral, where breathing starts.
            self._breathing_started_at = now

    def _command_at(self, now: float) -> RobotCommand:
        """Return the command at now: the move playing, or breathing, where the head points."""
        if self._move_trajectory.is_playing(now):
            return self._move_command_at(now)
        return self._breathing_command_at(now)

    def _breathing_command_at(self, now: float) -> RobotCommand:
        """Return breathing at now, where the head points."""
        head, antennas = get_breathing_pose(now - self._breathing_started_at)
        return RobotCommand(
            T_world_head=self._head_trajectory.head_pose_at(head, now),
            antennas_rad=antennas,
            body_yaw_world_rad=self._body_trajectory.yaw_world_rad_at(now),
        )

    def _move_command_at(self, now: float) -> RobotCommand:
        """Return the move playing at now, where the head points, and the sounds due."""
        head, antennas, body_yaw = self._move_trajectory.pose_at(now)
        return RobotCommand(
            T_world_head=self._head_trajectory.head_pose_at(head, now),
            antennas_rad=antennas,
            body_yaw_world_rad=self._body_trajectory.yaw_world_rad_at(now) + body_yaw,
            sounds=self._move_trajectory.sounds_due(),
            from_move=True,
        )
