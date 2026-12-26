"""Unit tests for SuddenNoiseDetector.

The detector is tested on made-up levels and on a recording from the robot.
It reads the measurements of each 20 ms frame of sound, as the sense hands them.
"""

import csv
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

from reachy_alive.perception.hearing.hearing_measurements import HearingMeasurements
from reachy_alive.perception.hearing.sudden_noise_detector import (
    Habituation,
    SuddenNoiseDetector,
)
from reachy_alive.state.hearing_facts import HearingFacts
from tests.perception.fake_robot import ALWAYS_MOVING_ROBOT, STILL_ROBOT, FakeRobot

DATA = Path(__file__).parent.parent / "data"
FRAME_S = 0.02  # one frame every 20 ms


def recorded_noises(frames: list[HearingMeasurements], robot=STILL_ROBOT) -> list[float]:
    """Feed the measurements of each frame to a fresh detector; return when it recorded noises.

    The facts only keep the last noise: fake facts keep every call instead.
    """
    facts = MagicMock(spec=HearingFacts)
    detector = SuddenNoiseDetector(facts, robot)
    for measurements in frames:
        detector.update(measurements)
    return [call.args[0] for call in facts.record_sudden_noise.call_args_list]


def noise_starts(levels_dbfs: list[float], robot=STILL_ROBOT) -> list[float]:
    """Feed one level per frame; return when sudden noises started.

    Each frame is read the moment its sound ends: both clocks agree.
    """
    return recorded_noises(
        [
            HearingMeasurements(
                perceived_at=round(i * FRAME_S, 2),
                time_listened_s=i * FRAME_S,
                level_dbfs=level_dbfs,
                voice_probability=0.0,
            )
            for i, level_dbfs in enumerate(levels_dbfs)
        ],
        robot,
    )


def steady(level_dbfs: float, duration_s: float) -> list[float]:
    """Return the same level for every frame of duration_s."""
    return [level_dbfs] * round(duration_s / FRAME_S)


# A loud sound

QUIET_ROOM_DBFS = -60.0
CLAP_DBFS = -10.0


def quiet_room_with(duration_s: float, sounds: dict[float, float]) -> list[float]:
    """Return the levels of a quiet room with short sounds in it.

    Args:
        duration_s: How long the room is listened to, in seconds.
        sounds: One frame-long sound per entry: {time in seconds: level in dBFS}.
    """
    levels = steady(QUIET_ROOM_DBFS, duration_s)
    for t, level_dbfs in sounds.items():
        levels[round(t / FRAME_S)] = level_dbfs
    return levels


def test_a_steady_room_is_quiet():
    assert noise_starts(steady(QUIET_ROOM_DBFS, 5.0)) == []


def test_a_clap_in_a_quiet_room_is_a_sudden_noise():
    assert noise_starts(quiet_room_with(3.0, {2.0: CLAP_DBFS})) == [2.0]


def test_a_sudden_noise_is_dated_when_its_frame_was_perceived():
    facts = HearingFacts()
    detector = SuddenNoiseDetector(facts, STILL_ROBOT)
    quiet = HearingMeasurements(
        perceived_at=10.0,
        time_listened_s=0.02,
        level_dbfs=QUIET_ROOM_DBFS,
        voice_probability=0.0,
    )
    clap = HearingMeasurements(
        perceived_at=10.02,
        time_listened_s=0.04,
        level_dbfs=CLAP_DBFS,
        voice_probability=0.0,
    )

    detector.update(quiet)
    detector.update(clap)

    assert facts.snapshot().last_sudden_noise_at == 10.02  # t, not the sound's clock


def test_a_clap_in_a_louder_room_still_counts():
    levels = steady(-40.0, 2.0) + [-5.0] + steady(-40.0, 1.0)

    assert noise_starts(levels) == [2.0]


def test_a_sentence_starting_in_a_quiet_room_is_not_sudden():
    # Measured on the robot: the start of a sentence jumps about 26 dB.
    levels = steady(QUIET_ROOM_DBFS, 2.0) + steady(-34.0, 0.5) + steady(QUIET_ROOM_DBFS, 1.0)

    assert noise_starts(levels) == []


# Loud in 4 frames, 10 dB at a time: 40 dB above the room, but never abrupt.
LOUD_VOICE_DBFS = [-50.0, -40.0, -30.0] + steady(-20.0, 0.3)


def test_a_loud_sound_that_is_not_abrupt_is_not_sudden():
    levels = steady(QUIET_ROOM_DBFS, 2.0) + LOUD_VOICE_DBFS + steady(QUIET_ROOM_DBFS, 1.0)

    assert noise_starts(levels) == []


def test_a_sound_that_rises_at_once_then_gets_loud_enough_is_sudden():
    # It rises 26 dB on the first frame, and passes 30 dB on the next one.
    levels = steady(QUIET_ROOM_DBFS, 2.0) + [-34.0, -28.0] + steady(QUIET_ROOM_DBFS, 1.0)

    assert noise_starts(levels) == [2.02]


def test_a_rise_too_long_before_the_sound_gets_loud_does_not_count():
    # The same rise, but it takes three more frames to get loud enough.
    levels = steady(QUIET_ROOM_DBFS, 2.0) + [-34.0, -34.0, -34.0, -28.0]

    assert noise_starts(levels) == []


def test_a_sound_rising_over_seconds_is_not_sudden():
    # 40 dB over 5 s: the background trails 8 dB/s x 2 s = 16 dB behind.
    rising_over_5_s = list(np.linspace(-60.0, -20.0, 250))
    levels = steady(QUIET_ROOM_DBFS, 2.0) + rising_over_5_s + steady(-20.0, 2.0)

    assert noise_starts(levels) == []


def test_a_sound_rising_over_seconds_is_not_sudden_even_in_bunches():
    # The sense fell behind: frames arrive 5 s at a time, all perceived at
    # once. On the sound's own clock, they are still 20 ms apart.
    rising_over_5_s = list(np.linspace(-60.0, -20.0, 250))
    levels = steady(QUIET_ROOM_DBFS, 5.0) + rising_over_5_s + steady(-20.0, 5.0)
    frames = [
        HearingMeasurements(
            perceived_at=(i // 250 + 1) * 5.0,
            time_listened_s=i * FRAME_S,
            level_dbfs=level_dbfs,
            voice_probability=0.0,
        )
        for i, level_dbfs in enumerate(levels)
    ]

    assert recorded_noises(frames) == []


def test_the_background_follows_a_room_that_got_louder():
    # After 10 s at -30 dBFS, a jump to -15 is only 15 dB above the background.
    levels = steady(QUIET_ROOM_DBFS, 2.0) + list(np.linspace(-60.0, -30.0, 250))
    levels += steady(-30.0, 10.0)

    assert noise_starts(levels + [-15.0]) == []


def test_a_noise_that_lasts_is_reported_once():
    levels = steady(QUIET_ROOM_DBFS, 2.0) + steady(CLAP_DBFS, 0.3) + steady(QUIET_ROOM_DBFS, 1.0)

    assert noise_starts(levels) == [2.0]


def test_a_room_getting_much_louder_at_once_is_reported_once():
    vacuum_switched_on = steady(QUIET_ROOM_DBFS, 2.0) + steady(-10.0, 10.0)

    assert noise_starts(vacuum_switched_on) == [2.0]


def test_the_background_keeps_following_the_room_while_the_robot_moves():
    # The room gets louder during a 10 s move. Once it is over, a jump to
    # -15 dBFS is only 15 dB above the background, if it kept following.
    levels = steady(QUIET_ROOM_DBFS, 2.0) + steady(-30.0, 10.0) + [-15.0]
    frames = [
        HearingMeasurements(
            perceived_at=round(i * FRAME_S, 2),
            time_listened_s=i * FRAME_S,
            level_dbfs=level_dbfs,
            voice_probability=0.0,
        )
        for i, level_dbfs in enumerate(levels)
    ]

    assert recorded_noises(frames, FakeRobot(moving_during=((2.0, 12.0),))) == []


def test_a_clap_while_the_robot_moves_itself_is_not_recorded():
    levels = quiet_room_with(3.0, {2.0: CLAP_DBFS})

    assert noise_starts(levels, robot=ALWAYS_MOVING_ROBOT) == []


def test_the_robots_own_sound_does_not_make_a_clap_after_the_move_expected():
    # A move from 2 to 4 s makes a sound at 3 s; a clap as loud comes at 6 s.
    levels = quiet_room_with(8.0, {3.0: -20.0, 6.0: -20.0})
    frames = [
        HearingMeasurements(
            perceived_at=round(i * FRAME_S, 2),
            time_listened_s=i * FRAME_S,
            level_dbfs=level_dbfs,
            voice_probability=0.0,
        )
        for i, level_dbfs in enumerate(levels)
    ]

    assert recorded_noises(frames, FakeRobot(moving_during=((2.0, 4.0),))) == [6.0]


# Habituation


def test_of_three_claps_in_a_row_only_the_first_is_sudden():
    claps_3_s_apart = {2.0: CLAP_DBFS, 5.0: CLAP_DBFS, 8.0: CLAP_DBFS}

    assert noise_starts(quiet_room_with(10.0, claps_3_s_apart)) == [2.0]


def test_claps_far_apart_are_each_sudden():
    claps_30_s_apart = {2.0: CLAP_DBFS, 32.0: CLAP_DBFS}

    assert noise_starts(quiet_room_with(35.0, claps_30_s_apart)) == [2.0, 32.0]


def test_a_door_slammed_again_minutes_later_is_sudden_again():
    door_slams = {2.0: -5.0, 302.0: -5.0}

    assert noise_starts(quiet_room_with(305.0, door_slams)) == [2.0, 302.0]


def test_a_much_louder_bang_right_after_claps_is_sudden():
    # The claps jump 40 dB, the bang 55 dB: much louder than what we got used to.
    claps_then_a_bang = {2.0: -20.0, 5.0: -20.0, 8.0: -5.0}

    assert noise_starts(quiet_room_with(10.0, claps_then_a_bang)) == [2.0, 8.0]


def test_a_loud_voice_does_not_make_the_next_clap_expected():
    # The voice at 2 s, a clap as loud at 5 s: only what is abrupt makes a habit.
    levels = steady(QUIET_ROOM_DBFS, 2.0) + LOUD_VOICE_DBFS
    levels += steady(QUIET_ROOM_DBFS, 5.0 - len(levels) * FRAME_S) + [-20.0]

    assert noise_starts(levels) == [5.0]


# Habituation, on its own: used to loud sounds for 10 s, unless 10 dB louder


def habituated_to_a_40_db_clap_at_0_s() -> Habituation:
    """Return a habituation that remembers one 40 dB clap, at 0 s."""
    habituation = Habituation(lasts_s=10.0, much_louder_db=10.0)
    habituation.remember(0.0, 40.0)
    return habituation


def test_nothing_is_expected_before_any_loud_sound():
    assert Habituation(lasts_s=10.0, much_louder_db=10.0).is_expected(0.0, 40.0) is False


def test_a_like_sound_moments_later_is_expected():
    assert habituated_to_a_40_db_clap_at_0_s().is_expected(3.0, 40.0) is True


def test_a_like_sound_once_the_habit_has_faded_is_not_expected():
    assert habituated_to_a_40_db_clap_at_0_s().is_expected(10.0, 40.0) is False


def test_a_much_louder_sound_moments_later_is_not_expected():
    assert habituated_to_a_40_db_clap_at_0_s().is_expected(3.0, 50.0) is False


# Forgetting, when the page switches hearing off


def listen(detector: SuddenNoiseDetector, levels_dbfs: list[float], start_s: float = 0.0) -> float:
    """Feed one level per frame, from start_s; return when the last frame ended."""
    t = start_s
    for level_dbfs in levels_dbfs:
        detector.update(
            HearingMeasurements(
                perceived_at=t,
                time_listened_s=t,
                level_dbfs=level_dbfs,
                voice_probability=0.0,
            )
        )
        t = round(t + FRAME_S, 2)
    return t


def test_a_room_that_got_louder_while_forgotten_is_no_sudden_noise():
    # Without forget, this is test_a_room_getting_much_louder_at_once_is_reported_once.
    facts = HearingFacts()
    detector = SuddenNoiseDetector(facts, STILL_ROBOT)
    t = listen(detector, steady(QUIET_ROOM_DBFS, 2.0))

    detector.forget()  # hearing switched off; meanwhile, the vacuum is switched on
    listen(detector, steady(-10.0, 10.0), start_s=t)

    assert facts.snapshot().last_sudden_noise_at is None


def test_forgetting_keeps_the_last_sudden_noise():
    facts = HearingFacts()
    detector = SuddenNoiseDetector(facts, STILL_ROBOT)
    listen(detector, quiet_room_with(3.0, {2.0: CLAP_DBFS}))

    detector.forget()

    assert facts.snapshot().last_sudden_noise_at == 2.0


# A recording from the robot's microphones (sprint B, through WebRTC from a
# laptop): one loudness level per 20 ms, no sound kept. hearing_levels.csv
# follows a script, timed by the clock printed on screen: silence until 10 s;
# a mouse put down at 10, 13 and 16 s on the robot's table, then at 20, 23 and
# 26 s on another table; talking from 30 to 40 s; claps at 48, 51 and 54 s;
# a knuckle knocking on the robot's table at 58 s.


def recorded_noise_starts(name: str) -> list[float]:
    """Feed a recording to a fresh detector; return when sudden noises started.

    Each row is a frame: read at clock_s, the clock printed on screen, to
    compare with the script; time_listened_s is the sound's own clock.
    """
    with open(DATA / name) as f:
        frames = [
            HearingMeasurements(
                perceived_at=float(row["clock_s"]),
                time_listened_s=float(row["time_listened_s"]),
                level_dbfs=float(row["level_dbfs"]),
                voice_probability=0.0,
            )
            for row in csv.DictReader(f)
        ]
    return recorded_noises(frames)


def noises_between(start_s: float, end_s: float) -> list[float]:
    """When sudden noises started in hearing_levels.csv, between two clock readings."""
    return [t for t in recorded_noise_starts("hearing_levels.csv") if start_s <= t < end_s]


def test_nothing_is_heard_before_the_script_starts():
    assert noises_between(0.0, 10.0) == []


def test_a_mouse_put_down_hard_is_sudden_once():
    # The first three, on the robot's table, didn't jump high enough. The
    # loudest, at 20 s, did; the two after it were expected.
    assert len(noises_between(10.0, 28.0)) == 1


def test_talking_is_not_a_sudden_noise():
    assert noises_between(30.0, 45.0) == []


def test_of_the_three_claps_only_the_first_is_sudden():
    assert len(noises_between(48.0, 57.0)) == 1


def test_a_knock_moments_after_the_claps_is_expected():
    # As loud as the claps, 5 s after the last one.
    assert noises_between(58.0, 61.0) == []


# Three longer recordings, made the same way (October 2026). Each starts with a
# minute of the room alone, then follows its script:
# - hearing_claps_quiet_room.csv and hearing_claps_tv_on.csv: a clap 1 m from
#   the robot every 4 s from 60 to 88 s, two of each: very soft, soft, normal,
#   hard. The TV plays all along in the second one.
# - hearing_talk.csv: short sentences from 60 to 75 s, then louder ones from
#   80 to 95 s, 1 m from the robot.
# The claps are too close together to be judged with the habit on: it is
# switched off, to see every noise the detector hears.

CLAPS_AT_S = [60.0, 64.0, 68.0, 72.0, 76.0, 80.0, 84.0, 88.0]
CLAP_WINDOW_S = 2.5  # the reaction time of the person clapping, then the clap


@pytest.fixture
def no_habituation(monkeypatch):
    """Make every loud sound a surprise, however close to the last one."""
    monkeypatch.setattr(SuddenNoiseDetector, "HABITUATION_S", 0.0)


def is_during_a_clap(at: float) -> bool:
    """Return whether a clap was asked for just before this clock reading."""
    return any(clap_at <= at < clap_at + CLAP_WINDOW_S for clap_at in CLAPS_AT_S)


def test_claps_in_a_quiet_room(no_habituation):
    noises = recorded_noise_starts("hearing_claps_quiet_room.csv")

    # Of 8: the two very soft ones aren't loud enough, and a soft one rises over two frames.
    assert len([at for at in noises if is_during_a_clap(at)]) == 5
    assert [at for at in noises if not is_during_a_clap(at)] == []


def test_claps_with_the_tv_on(no_habituation):
    noises = recorded_noise_starts("hearing_claps_tv_on.csv")

    assert len([at for at in noises if is_during_a_clap(at)]) == 1  # of 8: a hard one
    # A quiet scene, then a loud one: 32 dB above the background, but not abrupt.
    assert [at for at in noises if not is_during_a_clap(at)] == []


def test_talking_after_a_silence(no_habituation):
    # The first words after a silence: up to 37 dB above the background, but not abrupt.
    assert recorded_noise_starts("hearing_talk.csv") == []
