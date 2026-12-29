"""RobotController: the control loop, the only part of the app that drives the robot."""

import logging
import time

from reachy_mini import ReachyMini
from reachy_mini_safeshell import SafeShell
from websockets.exceptions import ConnectionClosed

from reachy_alive.control.commands import CommandedPose, MeasuredPose, RobotCommand
from reachy_alive.control.motion_generator import MotionGenerator
from reachy_alive.control.sound_player import SoundPlayer
from reachy_alive.decision.action_selector import ActionSelector
from reachy_alive.recorder import NullRecorder, Recorder
from reachy_alive.state.robot_state import RobotState
from reachy_alive.state.state import State, StateSnapshot

logger = logging.getLogger(__name__)


class RobotController:
    """Runs the control loop and executes the commands it receives.

    With its SoundPlayer, it is the only part that drives the robot. It decides
    nothing: the ActionSelector chooses, the MotionGenerator gives the command.
    It records in the robot's state what it sends, and when a move plays,
    waking up and going to sleep included.

    Each tick is due at a fixed time, every TICK_S. The slots a late tick
    missed are skipped, never caught up in a burst.
    """

    TICK_HZ = 50.0
    TICK_S = 1.0 / TICK_HZ

    def __init__(
        self,
        action_selector: ActionSelector,
        motion_generator: MotionGenerator,
        sound_player: SoundPlayer,
        recorder: Recorder | NullRecorder | None = None,
    ) -> None:
        """Keep who chooses, who plays, what starts the sounds, and what records.

        Args:
            action_selector: Chooses the move to start, each tick.
            motion_generator: Plays it, and returns each tick's command.
            sound_player: Starts each command's sounds in its own thread;
                started and stopped with the control loop.
            recorder: Records the poses measured and sent, and the moves;
                records nothing by default.
        """
        self.action_selector = action_selector
        self.motion_generator = motion_generator
        self.sound_player = sound_player
        self.recorder = recorder or NullRecorder()

    def run(self, reachy_mini: ReachyMini, state: State, stop_event) -> None:
        """Run the control loop until stop_event is set.

        Args:
            reachy_mini: Connected robot instance.
            state: Read once per tick, as a snapshot; its robot part is updated.
            stop_event: Set externally (e.g. on Ctrl+C) to terminate the loop.
        """
        robot = state.robot
        reachy_mini.enable_motors()
        self._set_move_playing(robot, True)
        try:
            reachy_mini.wake_up()
        finally:
            self._set_move_playing(robot, False)

        safe_shell = SafeShell(reachy_mini)
        self.sound_player.start()
        try:
            tick_due_at = time.monotonic()
            while not stop_event.is_set():
                now = time.monotonic()

                # Step 1 - Read: before the snapshot, so it holds the pose measured.
                measured_pose = MeasuredPose(
                    at=now, T_world_head=reachy_mini.get_current_head_pose()
                )
                robot.record_measured_pose(measured_pose)
                self.recorder.record("measured_pose", measured_pose)

                # Step 2 - Decide: on one snapshot, so every decision reads the same moment.
                snapshot = state.snapshot()
                proposal = self.action_selector.choose(snapshot, now)

                # Step 3 - Write: the command to the robot, and what was sent.
                command = self.motion_generator.tick(now, proposal)
                self._execute(command, safe_shell, robot, snapshot)
                tick_due_at = self._wait_for_next_tick(tick_due_at + self.TICK_S)
        finally:
            # Before going to sleep, which plays its own sound.
            self.sound_player.stop()
            self._set_move_playing(robot, True)
            # With the connection lost, both calls fail too: only a warning, so the
            # error that stopped the loop stays the last printed. The SDK raises
            # ConnectionError once it has noticed (about 1 s), ConnectionClosed before.
            try:
                reachy_mini.goto_sleep()
                reachy_mini.disable_motors()
            except (ConnectionError, ConnectionClosed):
                logger.warning(
                    "Could not put the robot to sleep: the connection to the daemon is lost"
                )

    def _execute(
        self,
        command: RobotCommand,
        safe_shell: SafeShell,
        robot: RobotState,
        snapshot: StateSnapshot,
    ) -> None:
        """Start the command's sounds, send its pose, and record both what it sent and why.

        Args:
            command: This tick's command.
            safe_shell: Sends the pose to the robot, corrected near the body shell.
            robot: Where to record what was sent.
            snapshot: The state at this tick.
        """
        for sound in command.sounds:
            self.sound_player.play(sound)
        sent = safe_shell.set_target(
            command.T_world_head, command.antennas_rad, command.body_yaw_world_rad
        )
        # The pose sent, which can differ from the command. None: no head was sent this tick.
        T_world_head, body_yaw_world_rad = sent or (
            command.T_world_head,
            command.body_yaw_world_rad,
        )
        commanded_pose = CommandedPose(
            at=time.monotonic(),
            T_world_head=T_world_head,
            antennas_rad=command.antennas_rad,
            body_yaw_world_rad=body_yaw_world_rad,
        )
        robot.record_commanded_pose(commanded_pose)
        self.recorder.record("commanded_pose", commanded_pose)
        self._record_whether_a_move_plays(command.from_move, robot, snapshot)

    def _record_whether_a_move_plays(
        self, from_move: bool, robot: RobotState, snapshot: StateSnapshot
    ) -> None:
        """Record when a move starts and ends, as the senses need to know."""
        if from_move != snapshot.robot.is_move_playing:
            self._set_move_playing(robot, from_move)

    def _set_move_playing(self, robot: RobotState, playing: bool) -> None:
        """Record whether a move plays, in the robot's state and the recording."""
        robot.set_move_playing(playing)
        self.recorder.record("move", {"at": time.monotonic(), "is_move_playing": playing})

    def _wait_for_next_tick(self, due_at: float) -> float:
        """Sleep until the next tick is due, and return when it was due.

        Skips, and logs, the slots that went by while this tick ran late.
        """
        now = time.monotonic()
        if now < due_at:
            time.sleep(due_at - now)
            return due_at

        late_s = now - due_at
        skipped_ticks = int(late_s // self.TICK_S)
        if skipped_ticks:
            logger.warning("Skipped %d ticks (%.0f ms late)", skipped_ticks, late_s * 1000)
        return due_at + skipped_ticks * self.TICK_S
