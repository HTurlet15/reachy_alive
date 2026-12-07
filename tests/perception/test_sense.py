"""Unit tests for Sense, the contract every sense follows."""

from dataclasses import dataclass
from unittest.mock import MagicMock

import pytest

from reachy_alive.perception.sense import Sense
from reachy_alive.state.state import State


@dataclass(frozen=True)
class MadeUpMeasurements:
    """The least measurements a sense can give."""

    perceived_at: float
    robot_moving_itself: bool


class MinimalSense(Sense):
    """A sense that writes only what it must: _measure."""

    def __init__(self, state: State, gives_nothing: bool = False) -> None:
        super().__init__(MagicMock(), state.robot, state.settings)
        self.gives_nothing = gives_nothing

    def _measure(
        self, perceived_at: float, robot_moving_itself: bool
    ) -> MadeUpMeasurements | None:
        if self.gives_nothing:
            return None
        return MadeUpMeasurements(
            perceived_at=perceived_at, robot_moving_itself=robot_moving_itself
        )


def test_a_sense_is_available_and_reads_as_fast_as_it_can_by_default():
    sense = MinimalSense(State())

    assert sense.is_available() is True
    assert sense.PERIOD_S == 0.0


def test_a_reading_gives_the_measurements_dated_by_the_reading():
    measurements = MinimalSense(State()).perceive(12.0)

    assert measurements == MadeUpMeasurements(perceived_at=12.0, robot_moving_itself=False)


def test_no_measurements_when_the_sensor_gave_nothing():
    assert MinimalSense(State(), gives_nothing=True).perceive(0.0) is None


def test_the_measurements_say_when_a_move_plays():
    state = State()
    state.robot.set_move_playing(True)

    assert MinimalSense(state).perceive(0.0).robot_moving_itself is True


def test_the_robot_still_moves_itself_until_it_settles():
    state = State()
    sense = MinimalSense(state)
    state.robot.set_move_playing(True)
    state.robot.set_move_playing(False)
    ended_at = state.robot.last_move_ended_at()

    assert sense.perceive(ended_at + 0.3).robot_moving_itself is True  # within SETTLE_AFTER_MOVE_S
    assert sense.perceive(ended_at + 0.6).robot_moving_itself is False


def test_a_sense_without_perceive_cannot_be_built():
    class ForgetfulSense(Sense):
        pass

    with pytest.raises(TypeError):
        ForgetfulSense(MagicMock(), State().robot, State().settings)
