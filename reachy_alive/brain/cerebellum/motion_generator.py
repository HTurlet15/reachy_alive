"""Plays the move it is given, one pose per tick, and breathes in between."""

import numpy as np

from reachy_alive.brain.basal_ganglia.proposal import Proposal
from reachy_alive.brain.cerebellum.breathing import get_breathing_pose
from reachy_alive.brain.cerebellum.head_trajectory import HeadTrajectory
from reachy_alive.brain.cerebellum.turn import Turn
from reachy_alive.moves.base import Move, ReturningToNeutral, SoundCue
from reachy_alive.shared_state import SharedState
from reachy_alive.spinal_cord.commands import RobotCommand


class MotionGenerator:
    """Cuts the move it is given into one command per tick.

    It never chooses. It is handed the proposal the ActionSelector chose,
    with a move to start, on one tick only, like pressing play on a remote;
    the generator then keeps what is playing, and since when, until it ends. It
    is the only one to write what is playing; the ActionSelector only asks
    whether a move is playing.

    A move plays to its end, then eases back to neutral from the last pose
    sent; until both are over, a move is playing. In between, the robot breathes,
    and the generator keeps the breathing's clock: how long the robot has been
    breathing tells the IdleManager when an idle move is due.

    Everything plays where the head points. A move describes the head in the
    local frame, straight ahead and level; the head trajectory points each
    head pose where the head looks (left or right, up or down), and the
    generator turns the body by the body's yaw, so a yawn recorded facing the
    front is played toward whoever the robot looks at. A proposal with a
    LookAt gives the head a new target, which it reaches easing in and out.
    When the head's target is beyond the dead zone from the body, the body
    starts turning there with it, more slowly: a glance turns the head alone.
    The body only turns: it never tilts.
    """

    # A head turn beyond the dead zone brings the body along, this many times
    # slower than the head. Provisional: to check on the robot.
    BODY_FOLLOW_DEAD_ZONE_DEG = 30.0
    BODY_SLOWER_THAN_HEAD = 1.5

    def __init__(self, shared_state: SharedState) -> None:
        """Keep where the way back to neutral starts from.

        Args:
            shared_state: Read the last pose sent, where each way back to
                neutral starts.
        """
        self._shared_state = shared_state
        # What is playing, and since when: None while the robot breathes.
        # Written only in _update_current_move. The start time is read only
        # while a move plays.
        self._current_move: Move | None = None
        self._current_move_started_at = 0.0
        self._cues_left: list[SoundCue] = []
        # When the current stretch of breathing began; None until the next tick.
        self._breathing_started_at: float | None = None
        # Where the head points at each moment, and where it is going. Its
        # target is set only in _update_head_trajectory.
        self._head_trajectory = HeadTrajectory()
        # Where the body faces, in radians: 0 is the robot's front.
        self._current_body_yaw_rad = 0.0
        # The body's last turn, over or not. Written only in _update_body_yaw.
        self._body_yaw_turn = Turn(from_rad=0.0, to_rad=0.0, started_at=0.0, duration_s=0.0)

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
        self._update_body_yaw(now)
        self._update_current_move(now, proposal)
        if self._current_move is None:
            return self._breathing_tick(now)
        return self._move_tick(now)

    def _update_head_trajectory(self, now: float, proposal: Proposal | None) -> None:
        """Give the head a new target, if one was proposed."""
        look_at = proposal.look_at if proposal is not None else None
        if look_at is not None and self._head_trajectory.is_new_target(look_at):
            self._head_trajectory.set_target(look_at, now)

    def _update_body_yaw(self, now: float) -> None:
        """Turn the body where the head goes, if beyond the dead zone; move it along its turn."""
        head_target_rad = self._head_trajectory.target_yaw_rad()
        head_target_from_body_rad = head_target_rad - self._current_body_yaw_rad
        head_target_beyond_dead_zone = abs(head_target_from_body_rad) > np.deg2rad(
            self.BODY_FOLLOW_DEAD_ZONE_DEG
        )
        if head_target_beyond_dead_zone and self._body_yaw_turn.to_rad != head_target_rad:
            self._body_yaw_turn = Turn(
                from_rad=self._current_body_yaw_rad,
                to_rad=head_target_rad,
                started_at=now,
                duration_s=self._head_trajectory.time_to_target_s() * self.BODY_SLOWER_THAN_HEAD,
            )
        self._current_body_yaw_rad = self._body_yaw_turn.direction_at(now)

    def _update_current_move(self, now: float, proposal: Proposal | None) -> None:
        """Start the move proposed, or keep the move playing, or move on from it."""
        current = self._current_move

        # 1. A move to start was proposed: it starts now.
        if proposal is not None and proposal.move_to_start is not None:
            self._set_current_move(proposal.move_to_start, now)
            return

        # 2. A move is playing: it goes on to its end, until sprint D.
        if current is not None and now - self._current_move_started_at < current.duration:
            return

        # 3. A move just ended: ease back to neutral from the last pose sent.
        if current is not None and not isinstance(current, ReturningToNeutral):
            self._set_current_move(self._way_back(now), now)
            return

        # 4. The way back is over, or nothing was playing: the robot breathes.
        self._current_move = None

    def _way_back(self, now: float) -> ReturningToNeutral:
        """Return the way back to neutral from the last pose sent.

        The pose sent is in the world frame: it already includes where the
        head points and where the body faces. The way back is a move like the
        others, written in the local frame, straight ahead, so both
        directions come off its start first; otherwise they would be added
        twice, and the robot would jump on the first tick.
        """
        last_pose_sent = self._shared_state.last_commanded_pose()
        body_yaw_sent = last_pose_sent.body_yaw
        if body_yaw_sent is None:
            body_yaw_sent = self._current_body_yaw_rad
        return ReturningToNeutral(
            (
                self._head_trajectory.world_to_local(last_pose_sent.head, now),
                last_pose_sent.antennas,
                body_yaw_sent - self._current_body_yaw_rad,
            )
        )

    def _set_current_move(self, move: Move, now: float) -> None:
        """Make move the one cut into ticks from now."""
        self._current_move = move
        self._current_move_started_at = now
        move.draw_variations()
        self._cues_left = list(move.sound_cues)
        # Every move ends at neutral, where breathing starts.
        self._breathing_started_at = None

    def is_move_playing(self, now: float) -> bool:
        """Return whether a move, or its way back to neutral, is still to play."""
        current = self._current_move
        if current is None:
            return False
        still_playing = now - self._current_move_started_at < current.duration
        return still_playing or not isinstance(current, ReturningToNeutral)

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
            body_yaw=self._current_body_yaw_rad,
        )

    def _move_tick(self, now: float) -> RobotCommand:
        """Return this tick of the move playing, where the head points, and the sounds due."""
        elapsed_s = now - self._current_move_started_at
        sounds = []
        while self._cues_left and self._cues_left[0].at_s <= elapsed_s:
            sounds.append(self._cues_left.pop(0).path)

        head, antennas, body_yaw = self._current_move.evaluate(elapsed_s)
        return RobotCommand(
            head=self._head_trajectory.local_to_world(head, now),
            antennas=antennas,
            body_yaw=self._current_body_yaw_rad + body_yaw,
            sounds=tuple(sounds),
            from_move=True,
        )
