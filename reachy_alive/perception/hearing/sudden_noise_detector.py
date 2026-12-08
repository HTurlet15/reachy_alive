"""Sudden noises: a loud sound nobody expected, like a clap or a door slamming."""

import logging
import math

from reachy_alive.perception.detector import Background, Detector, SchmittTrigger
from reachy_alive.perception.hearing.hearing_measurements import HearingMeasurements
from reachy_alive.state.hearing_facts import HearingFacts
from reachy_alive.state.robot_state import RobotSnapshot, RobotState

logger = logging.getLogger(__name__)


class SuddenNoiseDetector(Detector):
    """Spots sudden noises in the loudness of the sound: loud sounds nobody expected.

    A loud sound jumps well above the background, the level of the last few
    seconds, and goes on until it fades. It is expected when another one
    started moments ago and it isn't much louder: of three claps in a row,
    only the first is a sudden noise.

    The robot hears its own moves: it keeps tracking the sound then, but
    records no noise, and doesn't get used to its own sounds.
    """

    # Short enough for the background to track a room that gets louder,
    # long enough for a clap to stand out from it.
    BACKGROUND_TIME_CONSTANT_S = 2.0

    # A loud sound starts above the higher threshold and ends under the lower
    # one, through a SchmittTrigger: a lasting sound, like a vacuum cleaner,
    # counts once. The start of a sentence jumps about 26 dB: measured on the
    # robot.
    START_HEIGHT_DB = 30.0
    END_HEIGHT_DB = 10.0

    # A loud sound stays expected this long after the last one, unless it is
    # much louder.
    HABITUATION_S = 10.0
    MUCH_LOUDER_DB = 10.0

    def __init__(self, facts: HearingFacts, robot: RobotState) -> None:
        """Build the detector's mechanisms, from its settings."""
        super().__init__(facts, robot)
        self.forget()

    def forget(self) -> None:
        """Forget the room: its background, the loud sound going on, the habit.

        The room may have changed while the sense was off. The last sudden
        noise stays: it still happened.
        """
        # Every mechanism below runs on the sound's own clock: measurements.time_listened_s.
        self._background = Background(time_constant_s=self.BACKGROUND_TIME_CONSTANT_S)
        self._loud_sound_trigger = SchmittTrigger(
            on_threshold=self.START_HEIGHT_DB, off_threshold=self.END_HEIGHT_DB
        )
        self._habituation = Habituation(
            lasts_s=self.HABITUATION_S, much_louder_db=self.MUCH_LOUDER_DB
        )

    def _detect(self, measurements: HearingMeasurements, robot: RobotSnapshot) -> None:
        """Track the sound through one frame, and record a sudden noise if one starts on it."""
        # Judged before the sound is tracked and remembered, since both move what it
        # is judged against: the background (a sound would shrink its own jump), the
        # loud sound going on, and the habituation.
        height_db = self._background.height_of(measurements.level_dbfs)
        loud_sound_starts = self._loud_sound_trigger.would_turn_on(height_db)
        is_expected = self._habituation.is_expected(measurements.time_listened_s, height_db)
        self._track_sound(measurements, height_db)
        if loud_sound_starts:
            self._habituation.remember(measurements.time_listened_s, height_db)
        if loud_sound_starts and not is_expected:
            self._facts.record_sudden_noise(measurements.perceived_at)
            logger.info("Sudden noise")

    def _on_disturbed(self, measurements: HearingMeasurements, robot: RobotSnapshot) -> None:
        """Track the sound through one frame, without judging it: it is the robot's.

        The background and the loud sound going on stay up to date for when
        the move is over. The habituation doesn't remember the robot's own
        sounds: they say nothing about what to expect from the room.
        """
        height_db = self._background.height_of(measurements.level_dbfs)
        self._track_sound(measurements, height_db)

    def _track_sound(self, measurements: HearingMeasurements, height_db: float) -> None:
        """Update the background and the loud sound going on."""
        self._background.update(measurements.time_listened_s, measurements.level_dbfs)
        self._loud_sound_trigger.update(measurements.time_listened_s, height_db)


class Habituation:
    """Gets used to loud sounds: one is expected for a while after another, unless much louder.

    Every loud sound is remembered, even an expected one: a sound that keeps
    repeating stays expected, and only the first of three claps in a row is a
    surprise.
    """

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
        """Return whether a loud sound is expected: like one heard moments ago.

        Args:
            started_at: When the sound starts, in seconds, on the sound's own clock.
            height_db: How far it stands above the background.
        """
        heard_one_moments_ago = started_at - self._last_loud_sound_at < self._lasts_s
        much_louder = height_db >= self._last_loud_sound_height_db + self._much_louder_db
        return heard_one_moments_ago and not much_louder

    def remember(self, started_at: float, height_db: float) -> None:
        """Keep a loud sound in mind, expected or not."""
        self._last_loud_sound_at = started_at
        self._last_loud_sound_height_db = height_db
