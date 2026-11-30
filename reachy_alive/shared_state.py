"""Facts shared across threads: a blackboard any module can read."""

import threading
import time
from dataclasses import dataclass

import numpy as np

from reachy_alive.brain.sensory_cortex.touch.touch_features import ANTENNA_SIDES

DEFAULT_IDLE_MOVE_INTERVAL_RANGE_S = (20.0, 30.0)


@dataclass(frozen=True)
class Face3D:
    """A face in the world frame (frames.py): where its nose is, in meters.

    Attributes:
        x_m: Ahead of the robot.
        y_m: To its left.
        z_m: Above the neutral head.
    """

    x_m: float
    y_m: float
    z_m: float

    @property
    def distance_m(self) -> float:
        """Return how far the face is from the neutral head."""
        return float(np.linalg.norm([self.x_m, self.y_m, self.z_m]))


@dataclass(frozen=True)
class CommandedPose:
    """A pose RobotController sent to the robot: its efference copy.

    A fact, kept for anyone to read at any time: the touch sense compares it
    with where the antennas really are, and the way back to neutral starts
    from it. Unlike the RobotCommand it comes from, it says when it was sent,
    and holds no sound.

    Attributes:
        at: Monotonic clock reading (time.monotonic()) of when it was sent.
        head: 4x4 head pose matrix.
        antennas: Antenna angles, in radians.
        body_yaw: Body yaw, in radians; None when the body was left where it was.
    """

    at: float
    head: np.ndarray
    antennas: np.ndarray
    body_yaw: float | None = None


class VisionFacts:
    """What the robot sees, as facts. Read it as `shared_state.vision`.

    Each change is one event, written whole under the lock: a reader never
    sees a face that appeared without its position.
    """

    def __init__(self) -> None:
        """Start with no face seen."""
        self._lock = threading.Lock()
        self._face_seen_since: float | None = None
        self._last_face_lost_at: float | None = None
        self._main_face: Face3D | None = None

    # Face presence. Written by FacePresenceDetector.

    def record_face_appeared(self, at: float, face: Face3D) -> None:
        """Record that a face appeared at `at` (time.monotonic()), and where it is."""
        with self._lock:
            self._face_seen_since = at
            self._main_face = face

    def record_main_face(self, face: Face3D) -> None:
        """Record where the face in view is now."""
        with self._lock:
            self._main_face = face

    def record_face_lost(self, at: float) -> None:
        """Record that the face left the view at `at` (time.monotonic())."""
        with self._lock:
            self._face_seen_since = None
            self._last_face_lost_at = at
            self._main_face = None

    def forget_face(self) -> None:
        """Forget the face in view without recording that it left: the robot stopped looking."""
        with self._lock:
            self._face_seen_since = None
            self._main_face = None

    def face_seen_since(self) -> float | None:
        """Return since when a face is in view (time.monotonic()), or None if none is."""
        with self._lock:
            return self._face_seen_since

    def last_face_lost_at(self) -> float | None:
        """Return when the last face left the view (time.monotonic()), or None if none did yet."""
        with self._lock:
            return self._last_face_lost_at

    def main_face(self) -> Face3D | None:
        """Return the face in view, the nearest one if several, or None if none is."""
        with self._lock:
            return self._main_face


class InertialFacts:
    """What the robot feels through its inertial unit, as facts.

    Read it as `shared_state.inertial`.
    """

    def __init__(self) -> None:
        """Start with no bump felt."""
        self._lock = threading.Lock()
        self._last_bump_at: float | None = None

    # Bumps. Written by BumpDetector.

    def record_bump(self, at: float) -> None:
        """Record a bump felt at `at` (time.monotonic())."""
        with self._lock:
            self._last_bump_at = at

    def last_bump_at(self) -> float | None:
        """Return when the last bump was felt (time.monotonic()), or None if none yet."""
        with self._lock:
            return self._last_bump_at


class TouchFacts:
    """What the robot feels through its antennas, as facts. Read it as `shared_state.touch`."""

    def __init__(self) -> None:
        """Start with neither antenna pushed."""
        self._lock = threading.Lock()
        self._antenna_pushed_since: dict[str, float | None] = dict.fromkeys(ANTENNA_SIDES)

    # Antenna pushes. Written by AntennaPushDetector.

    def record_antenna_pushed_since(self, side: str, since: float | None) -> None:
        """Record since when an antenna is pushed (time.monotonic()), or None once it isn't.

        Args:
            side: "right" or "left", the robot's own sides.
            since: When the push started, or None.
        """
        with self._lock:
            self._antenna_pushed_since[side] = since

    def antenna_pushed_since(self, side: str) -> float | None:
        """Return since when an antenna is pushed (time.monotonic()), or None if it isn't.

        Args:
            side: "right" or "left", the robot's own sides.
        """
        with self._lock:
            return self._antenna_pushed_since[side]


class HearingFacts:
    """What the robot hears, as facts. Read it as `shared_state.hearing`."""

    def __init__(self) -> None:
        """Start with no sudden noise heard, and nobody speaking."""
        self._lock = threading.Lock()
        self._last_sudden_noise_at: float | None = None
        self._speaking_since: float | None = None
        self._last_speech_ended_at: float | None = None

    # Sudden noises. Written by SuddenNoiseDetector.

    def record_sudden_noise(self, at: float) -> None:
        """Record a sudden noise that started at `at` (time.monotonic())."""
        with self._lock:
            self._last_sudden_noise_at = at

    def last_sudden_noise_at(self) -> float | None:
        """Return when the last sudden noise started (time.monotonic()), or None if none yet."""
        with self._lock:
            return self._last_sudden_noise_at

    # Speech. Written by SpeechDetector.

    def record_speaking_since(self, since: float | None) -> None:
        """Record since when someone is speaking (time.monotonic()), or None once nobody is."""
        with self._lock:
            self._speaking_since = since

    def record_speech_ended(self, at: float) -> None:
        """Record that someone stopped speaking at `at` (time.monotonic())."""
        with self._lock:
            self._speaking_since = None
            self._last_speech_ended_at = at

    def speaking_since(self) -> float | None:
        """Return since when someone is speaking (time.monotonic()), or None if nobody is."""
        with self._lock:
            return self._speaking_since

    def last_speech_ended_at(self) -> float | None:
        """Return when someone last stopped speaking (time.monotonic()), or None if never."""
        with self._lock:
            return self._last_speech_ended_at


class SharedState:
    """Central, thread-safe blackboard of state shared across modules.

    It holds facts any module may read at any time, such as when the last
    move ended. It does not carry orders: a module that wants something done
    hands over a command instead (see reachy_alive.spinal_cord.commands).

    Methods are grouped by fact. Each group names its one writer; every
    other module only reads. The facts of a sense live in their own object,
    such as `vision`.

    Every read and write of its own facts holds one private lock, so a
    reader never sees half an update.

    Attributes:
        vision: What the robot sees.
        inertial: What the robot feels through its inertial unit.
        touch: What the robot feels through its antennas.
        hearing: What the robot hears.
    """

    def __init__(self) -> None:
        """Start with nothing known yet: no move, no pose sent, default settings."""
        self._lock = threading.Lock()
        self.vision = VisionFacts()
        self.inertial = InertialFacts()
        self.touch = TouchFacts()
        self.hearing = HearingFacts()
        self._move_playing = False
        self._last_move_ended_at: float | None = None
        self._commanded_pose: CommandedPose | None = None
        self._idle_move_interval_range_s = DEFAULT_IDLE_MOVE_INTERVAL_RANGE_S
        self._disabled_senses: set[str] = set()

    # Efference copy: what the robot is doing itself. Written by
    # RobotController.

    def set_move_playing(self, playing: bool) -> None:
        """Record whether RobotController is playing a move, and when the last one ended.

        Waking the robot up counts as a move.

        Args:
            playing: True when a move starts, False once it has ended.
        """
        with self._lock:
            self._move_playing = playing
            if not playing:
                self._last_move_ended_at = time.monotonic()

    def is_move_playing(self) -> bool:
        """Return whether RobotController is playing a move right now."""
        with self._lock:
            return self._move_playing

    def last_move_ended_at(self) -> float | None:
        """Return when the last move ended (time.monotonic()), or None if none did yet."""
        with self._lock:
            return self._last_move_ended_at

    def record_commanded_pose(self, pose: CommandedPose) -> None:
        """Record the pose RobotController just sent to the robot."""
        with self._lock:
            self._commanded_pose = pose

    def last_commanded_pose(self) -> CommandedPose | None:
        """Return the last pose RobotController sent, or None if none yet."""
        with self._lock:
            return self._commanded_pose

    # Settings. Written by the app's page, through its routes.

    def idle_move_interval_range_s(self) -> tuple[float, float]:
        """Return the (min, max) seconds to wait between two idle moves."""
        with self._lock:
            return self._idle_move_interval_range_s

    def set_idle_move_interval_range_s(self, min_s: float, max_s: float) -> None:
        """Replace the (min, max) seconds to wait between two idle moves.

        Args:
            min_s: Shortest wait, in seconds.
            max_s: Longest wait, in seconds.

        Raises:
            ValueError: If min_s is negative or greater than max_s.
        """
        if not 0.0 <= min_s <= max_s:
            raise ValueError(f"Invalid idle move interval: ({min_s}, {max_s})")
        with self._lock:
            self._idle_move_interval_range_s = (min_s, max_s)

    def is_sense_enabled(self, name: str) -> bool:
        """Return whether a sense should run: every sense does until the page switches it off.

        Args:
            name: The sense's NAME, such as "touch".
        """
        with self._lock:
            return name not in self._disabled_senses

    def set_sense_enabled(self, name: str, enabled: bool) -> None:
        """Switch a sense on or off.

        Args:
            name: The sense's NAME, such as "touch".
            enabled: False to switch it off, True to switch it back on.
        """
        with self._lock:
            if enabled:
                self._disabled_senses.discard(name)
            else:
                self._disabled_senses.add(name)
