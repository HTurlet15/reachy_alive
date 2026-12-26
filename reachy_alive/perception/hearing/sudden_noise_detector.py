"""Sudden noises: a loud sound nobody expected, like a clap or a door slamming."""

import logging
import math
from collections import deque

from reachy_alive.perception.detector import Background, Detector, SchmittTrigger
from reachy_alive.perception.hearing.hearing_measurements import HearingMeasurements
from reachy_alive.state.hearing_facts import HearingFacts
from reachy_alive.state.robot_state import RobotSnapshot, RobotState

logger = logging.getLogger(__name__)


class SuddenNoiseDetector(Detector):
    """Spots sudden noises in the loudness of the sound: loud, abrupt, and nobody expected them.

    - Loud: well above the background, the level of the last few seconds.
    - Abrupt: it rose at once, like a clap; a voice rises more slowly.
    - Expected: another one started moments ago, and it isn't much louder. Of
      three claps in a row, only the first is a sudden noise.

    It records nothing while the robot plays a move: it would hear itself.
    """

    # Short enough to track a room that gets louder, long enough for a clap to stand out.
    BACKGROUND_TIME_CONSTANT_S = 2.0

    # Above the background. Two thresholds, so a lasting sound (a vacuum cleaner) counts once.
    START_HEIGHT_DB = 30.0
    END_HEIGHT_DB = 10.0

    # Rise from one frame to the next. Measured: most claps 26 to 49 dB, a voice 21 at most.
    ABRUPT_RISE_DB = 25.0
    # A sound can rise first, and get loud enough a frame or two later.
    ABRUPT_WITHIN_FRAMES = 3

    # A loud sound is expected this long after the last one, unless it is much louder.
    HABITUATION_S = 10.0
    MUCH_LOUDER_DB = 10.0

    def __init__(self, facts: HearingFacts, robot: RobotState) -> None:
        """Build the detector's mechanisms, from its settings."""
        super().__init__(facts, robot)
        self.forget()

    def forget(self) -> None:
        """Forget the room, which may have changed; keep the last sudden noise recorded."""
        self._background = Background(time_constant_s=self.BACKGROUND_TIME_CONSTANT_S)
        self._loud_sound_trigger = SchmittTrigger(
            on_threshold=self.START_HEIGHT_DB, off_threshold=self.END_HEIGHT_DB
        )
        self._abruptness = Abruptness(within_frames=self.ABRUPT_WITHIN_FRAMES)
        self._habituation = Habituation(
            lasts_s=self.HABITUATION_S, much_louder_db=self.MUCH_LOUDER_DB
        )

    def _detect(self, measurements: HearingMeasurements, robot: RobotSnapshot) -> None:
        """Track the sound through one frame, and record a sudden noise if one starts on it."""
        # Judged before tracking this frame: it would raise the background it is compared to.
        height_db = self._background.height_of(measurements.level_dbfs)
        loud_sound_starts = self._loud_sound_trigger.would_turn_on(height_db)
        is_expected = self._habituation.is_expected(measurements.time_listened_s, height_db)
        self._track_sound(measurements, height_db)

        # Judged after tracking this frame: its own rise counts.
        is_abrupt = self._abruptness.biggest_rise_db() >= self.ABRUPT_RISE_DB
        if not (loud_sound_starts and is_abrupt):
            return
        # Talking makes no habit, or it would hide the next clap.
        self._habituation.remember(measurements.time_listened_s, height_db)
        if not is_expected:
            self._facts.record_sudden_noise(measurements.perceived_at)
            logger.info("Sudden noise")

    def _on_disturbed(self, measurements: HearingMeasurements, robot: RobotSnapshot) -> None:
        """Track the sound through one frame, without judging it: it is the robot's."""
        height_db = self._background.height_of(measurements.level_dbfs)
        self._track_sound(measurements, height_db)

    def _track_sound(self, measurements: HearingMeasurements, height_db: float) -> None:
        """Update the background, the last rises, and the loud sound going on."""
        self._background.update(measurements.time_listened_s, measurements.level_dbfs)
        self._abruptness.update(measurements.level_dbfs)
        self._loud_sound_trigger.update(measurements.time_listened_s, height_db)


class Abruptness:
    """The biggest rise in level from one frame to the next, over the last few frames."""

    def __init__(self, within_frames: int) -> None:
        """Set how many of the last frames count."""
        self._last_level_dbfs: float | None = None  # None until a first frame
        self._last_rises_db: deque[float] = deque(maxlen=within_frames)

    def update(self, level_dbfs: float) -> None:
        """Take in the next frame's level."""
        if self._last_level_dbfs is not None:
            self._last_rises_db.append(level_dbfs - self._last_level_dbfs)
        self._last_level_dbfs = level_dbfs

    def biggest_rise_db(self) -> float:
        """Return the biggest rise among the last frames; 0 before there are two."""
        return max(self._last_rises_db, default=0.0)


class Habituation:
    """Gets used to loud sounds: one is expected for a while after another, unless much louder."""

    def __init__(self, lasts_s: float, much_louder_db: float) -> None:
        """Set how long the habit lasts, and what breaks it.

        Args:
            lasts_s: How long a loud sound stays expected after the last one.
            much_louder_db: How much louder than the last one a sound must be
                to surprise anyway.
        """
        self._lasts_s = lasts_s
        self._much_louder_db = much_louder_db
        self._last_loud_sound_at = -math.inf
        self._last_loud_sound_height_db = -math.inf

    def is_expected(self, started_at: float, height_db: float) -> bool:
        """Return whether a loud sound is expected.

        Args:
            started_at: When the sound starts, in seconds, on the sound's own clock.
            height_db: How far it stands above the background.
        """
        heard_one_moments_ago = started_at - self._last_loud_sound_at < self._lasts_s
        much_louder = height_db >= self._last_loud_sound_height_db + self._much_louder_db
        return heard_one_moments_ago and not much_louder

    def remember(self, started_at: float, height_db: float) -> None:
        """Remember a loud sound, expected or not: one that keeps repeating stays expected."""
        self._last_loud_sound_at = started_at
        self._last_loud_sound_height_db = height_db
