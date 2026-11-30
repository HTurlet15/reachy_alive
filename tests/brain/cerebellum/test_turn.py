"""Unit tests for Turn: easing toward a direction, from a standstill or already moving."""

import math

import numpy as np
import pytest
from reachy_mini.utils.interpolation import InterpolationTechnique, time_trajectory

from reachy_alive.brain.cerebellum.turn import Turn

LEFT = math.radians(30)
STEP_S = 1e-6


def numerical_speed(turn, now):
    """The turn's speed at now, measured from two close directions."""
    return (turn.direction_at(now + STEP_S) - turn.direction_at(now - STEP_S)) / (2 * STEP_S)


def test_from_a_standstill_it_follows_the_sdk_min_jerk_curve():
    turn = Turn(from_rad=0.0, to_rad=LEFT, started_at=0.0, duration_s=1.0)

    for now in np.linspace(0.0, 1.0, 11):
        sdk = LEFT * time_trajectory(now, InterpolationTechnique.MIN_JERK)
        assert turn.direction_at(now) == pytest.approx(sdk)


def test_already_moving_it_starts_at_its_speed_and_arrives_still():
    turn = Turn(from_rad=0.0, to_rad=LEFT, started_at=0.0, duration_s=0.5, from_speed_rad_s=1.0)

    assert turn.direction_at(0.0) == 0.0
    assert numerical_speed(turn, now=STEP_S) == pytest.approx(1.0, abs=1e-3)
    assert turn.direction_at(0.5) == pytest.approx(LEFT)
    assert numerical_speed(turn, now=0.5 - STEP_S) == pytest.approx(0.0, abs=1e-3)


@pytest.mark.parametrize("now", [0.05, 0.2, 0.37, 0.49])
def test_speed_at_is_how_fast_the_direction_changes(now):
    turn = Turn(from_rad=0.1, to_rad=LEFT, started_at=0.0, duration_s=0.5, from_speed_rad_s=-0.8)

    assert turn.speed_at(now) == pytest.approx(numerical_speed(turn, now), abs=1e-4)


def test_once_over_it_stays_at_its_end_and_is_still():
    turn = Turn(from_rad=0.0, to_rad=LEFT, started_at=0.0, duration_s=0.5, from_speed_rad_s=1.0)

    assert turn.direction_at(3.0) == pytest.approx(LEFT)
    assert turn.speed_at(3.0) == 0.0


def test_a_turn_with_no_duration_is_at_its_end_at_once_and_still():
    turn = Turn(from_rad=0.0, to_rad=LEFT, started_at=0.0, duration_s=0.0, from_speed_rad_s=1.0)

    assert turn.direction_at(0.0) == LEFT
    assert turn.speed_at(0.0) == 0.0


def test_a_target_behind_its_motion_overshoots_a_little_then_comes_back():
    # Following someone walking left (15 degrees a second), who turns back.
    target = math.radians(-2)
    walking_speed = math.radians(15)
    turn = Turn(
        from_rad=0.0, to_rad=target, started_at=0.0, duration_s=0.5, from_speed_rad_s=walking_speed
    )

    farthest_left = max(turn.direction_at(now) for now in np.linspace(0.0, 0.5, 501))

    assert 0.0 < farthest_left < math.radians(2)  # carried on a little, as a head would
    assert turn.direction_at(0.5) == pytest.approx(target)
