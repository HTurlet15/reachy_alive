"""Unit tests for MoveTrajectory: a move, then its way back to neutral, then nothing."""

from pathlib import Path

import numpy as np

from reachy_alive.brain.cerebellum.move_trajectory import MoveTrajectory
from reachy_alive.moves.base import NEUTRAL_ANTENNAS_RAD, ReturningToNeutral, SoundCue
from tests.conftest import StillMove

SNEEZE = Path("/local/sneeze.wav")


def playing(move, now=0.0):
    """A move trajectory that started move at now."""
    trajectory = MoveTrajectory()
    trajectory.start(move, now)
    return trajectory


def test_nothing_plays_before_a_move():
    assert not MoveTrajectory().is_playing(now=1.0)


def test_it_gives_the_pose_of_the_move_playing():
    trajectory = playing(StillMove(duration=1.0))

    head, antennas, body_yaw = trajectory.pose_at(now=0.5)

    assert antennas == StillMove.ANTENNAS
    assert body_yaw == StillMove.BODY_YAW_RAD


def test_once_the_move_ends_its_way_back_starts_from_where_it_ended():
    trajectory = playing(StillMove(duration=1.0))

    trajectory.update(now=1.0)

    assert trajectory.is_playing(now=1.0)
    _, antennas, body_yaw = trajectory.pose_at(now=1.0)
    np.testing.assert_allclose(antennas, StillMove.ANTENNAS)  # where the move left the robot
    assert body_yaw == StillMove.BODY_YAW_RAD


def test_once_the_way_back_ends_nothing_plays():
    trajectory = playing(StillMove(duration=1.0))
    trajectory.update(now=1.0)  # the way back starts

    _, antennas, _ = trajectory.pose_at(now=1.0 + ReturningToNeutral.DURATION_S)
    trajectory.update(now=1.0 + ReturningToNeutral.DURATION_S)

    np.testing.assert_allclose(antennas, NEUTRAL_ANTENNAS_RAD, atol=1e-6)
    assert not trajectory.is_playing(now=1.0 + ReturningToNeutral.DURATION_S)


def test_a_move_that_ended_still_plays_until_its_way_back_has_started():
    # Asked before update on the tick it ends: the way back is still to come.
    trajectory = playing(StillMove(duration=1.0))

    assert trajectory.is_playing(now=1.0)


def test_each_sound_comes_due_once_on_the_update_that_reaches_it():
    trajectory = playing(StillMove(duration=1.0, sound_cues=[SoundCue(at_s=0.3, path=SNEEZE)]))
    due = []
    for now in (0.2, 0.3, 0.4):
        trajectory.update(now)
        due.append(trajectory.sounds_due())

    assert due == [(), (SNEEZE,), ()]


def test_asking_for_the_sounds_due_does_not_take_them():
    trajectory = playing(StillMove(duration=1.0, sound_cues=[SoundCue(at_s=0.0, path=SNEEZE)]))
    trajectory.update(now=0.0)

    assert trajectory.sounds_due() == (SNEEZE,)
    assert trajectory.sounds_due() == (SNEEZE,)


def test_starting_a_move_draws_its_variations():
    move = StillMove()

    playing(move)

    assert move.draws == 1
