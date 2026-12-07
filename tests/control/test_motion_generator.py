"""Tests for MotionGenerator: every pose played where the head points."""

import math

import numpy as np
import pytest

from reachy_alive.control.motion_generator import MotionGenerator
from reachy_alive.decision.proposal import LookAt, Proposal
from reachy_alive.moves.base import ReturningToNeutral
from tests.conftest import StillMove

LEFT = math.radians(15)  # inside the dead zone: the body stays
LOOK_LEFT = LookAt(yaw_world_rad=LEFT, pitch_world_rad=0.0, duration_s=0.0)
DOWN = math.radians(10)
LOOK_LEFT_AND_DOWN = LookAt(yaw_world_rad=LEFT, pitch_world_rad=DOWN, duration_s=0.0)
FAR_LEFT = math.radians(45)  # beyond it: the body follows
TICK_S = 0.02


def turned_by(yaw_rad):
    """The 4x4 turn around the vertical axis, to compare heads with."""
    cos, sin = math.cos(yaw_rad), math.sin(yaw_rad)
    return np.array([[cos, -sin, 0, 0], [sin, cos, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])


def tilted_by(pitch_rad):
    """The 4x4 tilt around the side axis, positive down, to compare heads with."""
    cos, sin = math.cos(pitch_rad), math.sin(pitch_rad)
    return np.array([[cos, 0, sin, 0], [0, 1, 0, 0], [-sin, 0, cos, 0], [0, 0, 0, 1]])


def yaw_of(head):
    """The head's turn around the vertical axis, for a pose with no roll or pitch."""
    return math.atan2(head[1, 0], head[0, 0])


def play(first_proposal, until_s=3.0, later_proposals=None):
    """Tick a MotionGenerator on a simulated clock, and return its commands.

    first_proposal is handed over on the first tick only, like any order;
    later_proposals maps a tick's index to the proposal handed over on it.
    """
    proposals = {0: first_proposal, **(later_proposals or {})}
    generator = MotionGenerator()
    return [generator.tick(i * TICK_S, proposals.get(i)) for i in range(round(until_s / TICK_S))]


def test_looking_at_the_front_changes_nothing():
    command = MotionGenerator().tick(
        0.0, Proposal(source="test", move_to_start=StillMove(duration=1.0))
    )

    np.testing.assert_allclose(command.T_world_head, StillMove.HEAD)
    assert command.body_yaw_world_rad == pytest.approx(StillMove.BODY_YAW_RAD)


def test_breathing_is_played_where_the_head_points():
    in_front = play(None, until_s=1.0)
    looking_left = play(Proposal(source="test", look_at=LOOK_LEFT), until_s=1.0)

    for front, left in zip(in_front, looking_left, strict=True):
        np.testing.assert_allclose(left.T_world_head, turned_by(LEFT) @ front.T_world_head)
        np.testing.assert_allclose(left.antennas_rad, front.antennas_rad)
        assert left.body_yaw_world_rad == pytest.approx(0.0)


def test_a_move_is_played_where_the_head_points():
    move = StillMove(duration=1.0)
    commands = play(Proposal(source="test", move_to_start=move, look_at=LOOK_LEFT))

    move_ticks = commands[:50]
    assert all(command.from_move for command in move_ticks)
    for command in move_ticks:
        np.testing.assert_allclose(command.T_world_head, turned_by(LEFT) @ StillMove.HEAD)
        assert command.body_yaw_world_rad == pytest.approx(StillMove.BODY_YAW_RAD)


def test_the_way_back_starts_where_the_move_ended_without_a_jump():
    move = StillMove(duration=1.0)
    commands = play(Proposal(source="test", move_to_start=move, look_at=LOOK_LEFT))

    last_of_the_move, first_of_the_way_back = commands[49], commands[50]
    np.testing.assert_allclose(
        first_of_the_way_back.T_world_head, last_of_the_move.T_world_head, atol=1e-9
    )
    assert first_of_the_way_back.body_yaw_world_rad == pytest.approx(
        last_of_the_move.body_yaw_world_rad
    )


def test_after_the_way_back_the_head_still_points_in_the_direction():
    move = StillMove(duration=1.0)
    commands = play(Proposal(source="test", move_to_start=move, look_at=LOOK_LEFT))

    breathing_again = commands[50 + round(ReturningToNeutral.DURATION_S / TICK_S)]
    assert not breathing_again.from_move
    assert yaw_of(breathing_again.T_world_head) == pytest.approx(LEFT)
    assert breathing_again.body_yaw_world_rad == pytest.approx(0.0)


def test_the_head_eases_toward_the_direction():
    look_left_in_1_s = LookAt(yaw_world_rad=LEFT, pitch_world_rad=0.0, duration_s=1.0)
    commands = play(Proposal(source="test", look_at=look_left_in_1_s), until_s=1.5)

    yaws = [yaw_of(command.T_world_head) for command in commands]
    assert yaws[0] == pytest.approx(0.0)
    assert yaws[5] < 0.1 * LEFT  # slow at first: 0.1 s in, under a tenth of the way
    assert yaws[25] == pytest.approx(LEFT / 2)  # halfway at half the time
    assert yaws[50] == pytest.approx(LEFT)
    assert yaws[-1] == pytest.approx(LEFT)  # and stays there
    assert all(command.body_yaw_world_rad == pytest.approx(0.0) for command in commands)


def test_a_new_direction_mid_turn_starts_from_where_the_head_points():
    look_left_in_1_s = LookAt(yaw_world_rad=LEFT, pitch_world_rad=0.0, duration_s=1.0)
    look_right_in_1_s = LookAt(yaw_world_rad=-LEFT, pitch_world_rad=0.0, duration_s=1.0)
    commands = play(
        Proposal(source="test", look_at=look_left_in_1_s),
        until_s=2.0,
        later_proposals={20: Proposal(source="test", look_at=look_right_in_1_s)},
    )

    only_left = play(Proposal(source="test", look_at=look_left_in_1_s), until_s=2.0)

    yaws = [yaw_of(command.T_world_head) for command in commands]
    assert 0.0 < yaws[19] < LEFT
    # On the tick of the new direction, the head is where the first turn had it.
    assert yaws[20] == pytest.approx(yaw_of(only_left[20].T_world_head))
    assert yaws[70] == pytest.approx(-LEFT)


def test_the_same_direction_again_does_not_restart_the_turn():
    look_left = Proposal(
        source="test", look_at=LookAt(yaw_world_rad=LEFT, pitch_world_rad=0.0, duration_s=1.0)
    )
    commands = play(look_left, until_s=1.5, later_proposals=dict.fromkeys(range(1, 75), look_left))

    assert yaw_of(commands[50].T_world_head) == pytest.approx(LEFT)


def test_a_glance_does_not_turn_the_body():
    commands = play(Proposal(source="test", look_at=LOOK_LEFT), until_s=3.0)

    assert all(command.body_yaw_world_rad == pytest.approx(0.0) for command in commands)


def test_a_look_beyond_the_dead_zone_brings_the_body_more_slowly():
    look_far_left_in_1_s = LookAt(yaw_world_rad=FAR_LEFT, pitch_world_rad=0.0, duration_s=1.0)
    commands = play(Proposal(source="test", look_at=look_far_left_in_1_s), until_s=2.0)

    halfway = commands[25]
    assert halfway.body_yaw_world_rad > 0.0  # it starts at once
    assert yaw_of(halfway.T_world_head) - halfway.body_yaw_world_rad > math.radians(
        5
    )  # the head leads
    assert yaw_of(commands[50].T_world_head) == pytest.approx(FAR_LEFT)
    assert commands[75].body_yaw_world_rad == pytest.approx(FAR_LEFT)  # 1.5 times the head's 1 s
    assert yaw_of(commands[75].T_world_head) == pytest.approx(FAR_LEFT)  # the head stays


# Up and down


def test_breathing_is_tilted_and_turned_where_the_head_points():
    straight_ahead = play(None, until_s=1.0)
    left_and_down = play(Proposal(source="test", look_at=LOOK_LEFT_AND_DOWN), until_s=1.0)

    for ahead, pointed in zip(straight_ahead, left_and_down, strict=True):
        np.testing.assert_allclose(
            pointed.T_world_head, turned_by(LEFT) @ tilted_by(DOWN) @ ahead.T_world_head
        )


def test_a_move_is_tilted_too():
    move = StillMove(duration=1.0)
    commands = play(Proposal(source="test", move_to_start=move, look_at=LOOK_LEFT_AND_DOWN))

    for command in commands[:50]:
        np.testing.assert_allclose(
            command.T_world_head, turned_by(LEFT) @ tilted_by(DOWN) @ StillMove.HEAD
        )


def test_the_way_back_starts_without_a_jump_when_the_head_is_tilted():
    move = StillMove(duration=1.0)
    commands = play(Proposal(source="test", move_to_start=move, look_at=LOOK_LEFT_AND_DOWN))

    last_of_the_move, first_of_the_way_back = commands[49], commands[50]
    np.testing.assert_allclose(
        first_of_the_way_back.T_world_head, last_of_the_move.T_world_head, atol=1e-9
    )


def test_the_body_never_tilts():
    commands = play(Proposal(source="test", look_at=LOOK_LEFT_AND_DOWN), until_s=0.5)

    assert all(command.body_yaw_world_rad == pytest.approx(0.0) for command in commands)
