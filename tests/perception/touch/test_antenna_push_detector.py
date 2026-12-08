"""Unit tests for ExpectedRange (where one antenna may be) and AntennaPushDetector.

A sample is (t, target_rad, present_rad): when the antenna was read, where
it was sent, and where it was measured. Samples are handed to the detector
on the left antenna, the right one staying on its target. The detector is
tested first on made-up samples, one rule per test, then on recordings
from the robot.
"""

import csv
import itertools
import math
from pathlib import Path

import numpy as np

from reachy_alive.control.commands import CommandedPose
from reachy_alive.perception.touch.antenna_push_detector import (
    AntennaPushDetector,
    ExpectedRange,
)
from reachy_alive.perception.touch.touch_measurements import TouchMeasurements
from reachy_alive.state.touch_facts import TouchFacts
from tests.perception.fake_robot import STILL_ROBOT, FakeRobot

DATA = Path(__file__).parent.parent / "data"
RIGHT, LEFT = 0, 1  # the SDK's order for the antennas, on the real robot
MOTOR_DELAY_S = 0.08  # how far behind its target a healthy motor runs


def times_at_50_hz(duration_s: float) -> list[float]:
    """Return the times of 50 readings per second, from 0 to duration_s."""
    return [i / 50 for i in range(int(duration_s * 50))]


def breathing_sway_rad(t: float) -> float:
    """Return the antenna sway of breathing at time t: ±15° at 0.25 Hz, in radians."""
    return math.radians(15.0) * math.sin(2 * math.pi * 0.25 * t)


def hand_to_left_antenna(detector: AntennaPushDetector, robot: FakeRobot, sample) -> None:
    """Hand one sample to the detector, on the left antenna; the right one stays on its target.

    The target is the pose the robot sent at t, as RobotController records it.
    """
    t, target_rad, present_rad = sample
    robot.last_commanded_pose = CommandedPose(
        at=t, T_world_head=np.eye(4), antennas_rad=np.array([0.0, target_rad])
    )
    detector.update(TouchMeasurements(perceived_at=t, measured_rad=(0.0, present_rad)))


def push_starts(samples, detector_class=AntennaPushDetector) -> list[float]:
    """Hand samples to a fresh detector, on the left antenna; return when each push started."""
    facts, robot = TouchFacts(), FakeRobot()
    detector = detector_class(facts, robot)
    starts = []
    for sample in samples:
        hand_to_left_antenna(detector, robot, sample)
        push_started_at = facts.snapshot().antenna("left").last_push_started_at
        if push_started_at is not None and push_started_at not in starts:
            starts.append(push_started_at)
    return starts


def recorded_samples(name: str, antenna: int) -> list[tuple[float, float, float]]:
    """Return the samples of one antenna from a recording in tests' data folder."""
    with open(DATA / name) as f:
        return [
            (float(r["t_s"]), float(r[f"target_{antenna}"]), float(r[f"present_{antenna}"]))
            for r in csv.DictReader(f)
        ]


def stretches_between_moves(samples) -> list[list[tuple[float, float, float]]]:
    """Split samples where the sense went quiet for a move (a gap over 0.1 s).

    The detector forgets its pushes during each move, as these tests do.
    """
    stretches = [[samples[0]]]
    for previous, sample in itertools.pairwise(samples):
        if sample[0] - previous[0] > 0.1:
            stretches.append([])
        stretches[-1].append(sample)
    return stretches


# ExpectedRange, on its own: targets may be reached 50 to 250 ms late.


def expected_range_sent_to_0_rad_from_0_to_1_s() -> ExpectedRange:
    """Return a range whose antenna was sent to 0 rad, from 0 to 1 s."""
    expected_range = ExpectedRange(min_delay_s=0.05, max_delay_s=0.25)
    for t in times_at_50_hz(1.0):
        expected_range.remember_commanded(t, 0.0)
    return expected_range


def test_nothing_is_outside_the_range_before_a_target_was_sent_long_enough_ago():
    expected_range = ExpectedRange(min_delay_s=0.05, max_delay_s=0.25)
    expected_range.remember_commanded(0.0, 0.0)

    assert expected_range.gap_outside_deg(0.0, math.radians(30.0)) == 0.0


def test_an_antenna_on_its_target_is_inside_the_range():
    assert expected_range_sent_to_0_rad_from_0_to_1_s().gap_outside_deg(1.0, 0.0) == 0.0


def test_the_gap_is_measured_from_the_edge_of_the_range():
    gap_deg = expected_range_sent_to_0_rad_from_0_to_1_s().gap_outside_deg(1.0, math.radians(10.0))

    assert math.isclose(gap_deg, 10.0)


# Made-up samples: one rule per test.


def test_an_antenna_on_its_target_is_not_pushed():
    on_target = [(t, math.radians(10.0), math.radians(10.0)) for t in times_at_50_hz(2.0)]

    assert push_starts(on_target) == []


def test_a_motor_reaching_its_targets_late_is_not_pushed():
    late_by_the_motor_delay = [
        (t, breathing_sway_rad(t), breathing_sway_rad(t - MOTOR_DELAY_S))
        for t in times_at_50_hz(8.0)
    ]

    assert push_starts(late_by_the_motor_delay) == []


def test_measurements_late_by_up_to_200_ms_are_not_a_push():
    late_by_200_ms = [
        (t, breathing_sway_rad(t), breathing_sway_rad(t - 0.2)) for t in times_at_50_hz(8.0)
    ]

    assert push_starts(late_by_200_ms) == []


def test_moving_the_antenna_away_starts_a_push():
    moved_10_degrees_at_1_s = [
        (t, 0.0, 0.0 if t < 1.0 else math.radians(10.0)) for t in times_at_50_hz(2.0)
    ]

    assert push_starts(moved_10_degrees_at_1_s) == [1.0]


def test_a_push_lasts_until_the_gap_falls_under_the_release_threshold():
    # With the class's thresholds: a push starts at 5° and ends under 3°.
    facts, robot = TouchFacts(), FakeRobot()
    detector = AntennaPushDetector(facts, robot)
    for t in times_at_50_hz(1.0):
        hand_to_left_antenna(detector, robot, (t, 0.0, 0.0))

    hand_to_left_antenna(detector, robot, (1.00, 0.0, math.radians(6.0)))
    assert facts.snapshot().antenna("left").is_pushed
    assert facts.snapshot().antenna("left").last_push_started_at == 1.00  # reaches 5°: starts
    hand_to_left_antenna(detector, robot, (1.02, 0.0, math.radians(4.0)))
    assert facts.snapshot().antenna("left").is_pushed
    # between 3° and 5°: goes on
    assert facts.snapshot().antenna("left").last_push_started_at == 1.00
    hand_to_left_antenna(detector, robot, (1.04, 0.0, math.radians(2.0)))
    assert not facts.snapshot().antenna("left").is_pushed  # under 3°: ends


# Recordings from the robot, from the sprint B spike:
# - antennas_hold.csv: both antennas held still; three short pushes on the
#   left, three on the right, then the left held pushed twice.
# - antennas_sway_check.csv: both antennas swaying like breathing, untouched.
# - antennas_sway.csv: the same, untouched for the first 20 s.
# - antennas_in_app.csv: recorded by TouchSense in the app, run from a
#   laptop, untouched, with moves in between.
# The right antenna of that robot catches in its gearbox: it moves in jerks.


def test_finds_every_push_on_each_antenna():
    assert len(push_starts(recorded_samples("antennas_hold.csv", LEFT))) == 5
    assert len(push_starts(recorded_samples("antennas_hold.csv", RIGHT))) == 3


def test_swaying_antennas_are_not_pushed():
    assert push_starts(recorded_samples("antennas_sway_check.csv", LEFT)) == []
    assert push_starts(recorded_samples("antennas_sway_check.csv", RIGHT)) == []


def test_without_the_motor_delay_the_jerky_antenna_reads_as_pushed():
    class NoDelayDetector(AntennaPushDetector):
        MIN_DELAY_S = MAX_DELAY_S = 0.0

    samples = recorded_samples("antennas_sway_check.csv", RIGHT)

    assert push_starts(samples, detector_class=NoDelayDetector) != []


def test_the_left_antenna_is_not_pushed_while_swaying_untouched():
    # Only the left: on this recording, the right antenna's jerks read as pushes.
    untouched = [s for s in recorded_samples("antennas_sway.csv", LEFT) if s[0] < 20.0]

    assert push_starts(untouched) == []


def test_the_left_antenna_is_not_pushed_in_the_app_despite_frozen_measurements():
    # Over the network, the measured positions sometimes stop updating for
    # up to 0.26 s while the targets keep moving.
    for stretch in stretches_between_moves(recorded_samples("antennas_in_app.csv", LEFT)):
        assert push_starts(stretch) == []


# Both antennas at once, from measurements to facts.

NEUTRAL_RAD = (-0.17, 0.17)  # (right, left)


def follow(detector: AntennaPushDetector, robot: FakeRobot, start_s: float, duration_s: float,
           measured_rad, antennas_on=(True, True)) -> float:
    """Hand measurements every 20 ms, antennas sent to NEUTRAL_RAD; return the time after.

    An antenna switched off isn't read: its measurement is None.
    """
    t = start_s
    while t < start_s + duration_s - 1e-9:
        robot.last_commanded_pose = CommandedPose(
            at=t, T_world_head=np.eye(4), antennas_rad=np.array(NEUTRAL_RAD)
        )
        read_rad = tuple(
            rad if on else None for rad, on in zip(measured_rad, antennas_on, strict=True)
        )
        detector.update(TouchMeasurements(perceived_at=t, measured_rad=read_rad))
        t = round(t + 0.02, 6)
    return t


def test_a_push_is_recorded_on_the_antenna_moved_away():
    facts, robot = TouchFacts(), FakeRobot()
    detector = AntennaPushDetector(facts, robot)
    t = follow(detector, robot, 0.0, 0.5, NEUTRAL_RAD)

    follow(detector, robot, t, 0.02, (NEUTRAL_RAD[0], NEUTRAL_RAD[1] + math.radians(10.0)))

    assert facts.snapshot().antenna("left").is_pushed
    assert facts.snapshot().antenna("left").last_push_started_at == t
    assert not facts.snapshot().antenna("right").is_pushed


def test_a_released_antenna_is_no_longer_pushed():
    facts, robot = TouchFacts(), FakeRobot()
    detector = AntennaPushDetector(facts, robot)
    t = follow(detector, robot, 0.0, 0.5, NEUTRAL_RAD)
    t = follow(detector, robot, t, 0.2, (NEUTRAL_RAD[0] + math.radians(10.0), NEUTRAL_RAD[1]))

    follow(detector, robot, t, 0.02, NEUTRAL_RAD)

    assert not facts.snapshot().antenna("right").is_pushed


def test_nothing_is_pushed_while_the_robot_moves_itself():
    facts, robot = TouchFacts(), FakeRobot(moving_during=((0.5, 1.0),))
    detector = AntennaPushDetector(facts, robot)
    t = follow(detector, robot, 0.0, 0.5, NEUTRAL_RAD)
    far_away = (NEUTRAL_RAD[0] + math.radians(30.0), NEUTRAL_RAD[1] + math.radians(30.0))

    follow(detector, robot, t, 0.5, far_away)  # the robot moves itself

    assert not facts.snapshot().antenna("right").is_pushed
    assert not facts.snapshot().antenna("left").is_pushed


def test_a_push_is_forgotten_once_the_robot_moves_itself():
    facts, robot = TouchFacts(), FakeRobot(moving_during=((0.7, 0.72),))
    detector = AntennaPushDetector(facts, robot)
    t = follow(detector, robot, 0.0, 0.5, NEUTRAL_RAD)
    pushed = (NEUTRAL_RAD[0], NEUTRAL_RAD[1] + math.radians(10.0))
    t = follow(detector, robot, t, 0.2, pushed)

    follow(detector, robot, t, 0.02, pushed)  # the robot moves itself

    assert not facts.snapshot().antenna("left").is_pushed


def test_nothing_is_judged_before_a_pose_was_sent():
    facts = TouchFacts()
    detector = AntennaPushDetector(facts, FakeRobot())  # nothing sent yet
    far_away = (NEUTRAL_RAD[0] + math.radians(30.0), NEUTRAL_RAD[1] + math.radians(30.0))

    for t in times_at_50_hz(1.0):
        detector.update(TouchMeasurements(perceived_at=t, measured_rad=far_away))

    assert not facts.snapshot().antenna("right").is_pushed
    assert not facts.snapshot().antenna("left").is_pushed


def test_forgetting_clears_every_push():
    facts = TouchFacts()
    detector = AntennaPushDetector(facts, STILL_ROBOT)
    facts.record_antenna_push_started("right", 3.0)

    detector.forget()

    assert not facts.snapshot().antenna("right").is_pushed
    assert not facts.snapshot().antenna("left").is_pushed


# An antenna switched off from the page, such as a faulty one.

RIGHT_OFF = (False, True)  # (right, left)


def test_an_antenna_switched_off_is_never_pushed_and_the_other_still_is():
    facts, robot = TouchFacts(), FakeRobot()
    detector = AntennaPushDetector(facts, robot)
    t = follow(detector, robot, 0.0, 0.5, NEUTRAL_RAD, antennas_on=RIGHT_OFF)
    both_far = (NEUTRAL_RAD[0] + math.radians(30.0), NEUTRAL_RAD[1] + math.radians(10.0))

    follow(detector, robot, t, 0.2, both_far, antennas_on=RIGHT_OFF)

    assert not facts.snapshot().antenna("right").is_pushed
    assert facts.snapshot().antenna("left").is_pushed
    assert facts.snapshot().antenna("left").last_push_started_at == t


def test_a_push_is_forgotten_once_its_antenna_is_switched_off():
    facts, robot = TouchFacts(), FakeRobot()
    detector = AntennaPushDetector(facts, robot)
    t = follow(detector, robot, 0.0, 0.5, NEUTRAL_RAD)
    right_pushed = (NEUTRAL_RAD[0] + math.radians(10.0), NEUTRAL_RAD[1])
    t = follow(detector, robot, t, 0.2, right_pushed)

    follow(detector, robot, t, 0.02, right_pushed, antennas_on=RIGHT_OFF)

    assert not facts.snapshot().antenna("right").is_pushed


def test_an_antenna_switched_back_on_is_judged_afresh():
    facts, robot = TouchFacts(), FakeRobot()
    detector = AntennaPushDetector(facts, robot)
    right_pushed = (NEUTRAL_RAD[0] + math.radians(10.0), NEUTRAL_RAD[1])
    t = follow(detector, robot, 0.0, 0.5, NEUTRAL_RAD)
    t = follow(detector, robot, t, 0.2, right_pushed)
    t = follow(detector, robot, t, 1.0, right_pushed, antennas_on=RIGHT_OFF)
    switched_back_on_at = t

    follow(detector, robot, t, 0.2, right_pushed)

    # Still held away, so pushed again, but dated after it was switched back on.
    assert facts.snapshot().antenna("right").is_pushed
    assert facts.snapshot().antenna("right").last_push_started_at > switched_back_on_at
