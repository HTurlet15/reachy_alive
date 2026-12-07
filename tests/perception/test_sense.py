"""Unit tests for Sense, the contract every sense follows."""

from unittest.mock import MagicMock

import pytest

from reachy_alive.perception.measurements import Measurements
from reachy_alive.perception.sense import Sense
from reachy_alive.state.state import State


class MinimalSense(Sense):
    """A sense that writes only what it must: _measure."""

    def __init__(self, state: State, gives_nothing: bool = False) -> None:
        super().__init__(MagicMock(), state.robot, state.settings)
        self.gives_nothing = gives_nothing

    def _measure(self, perceived_at: float) -> Measurements | None:
        if self.gives_nothing:
            return None
        return Measurements(perceived_at=perceived_at)


def test_a_sense_is_available_and_reads_as_fast_as_it_can_by_default():
    sense = MinimalSense(State())

    assert sense.is_available() is True
    assert sense.PERIOD_S == 0.0


def test_a_reading_gives_the_measurements_dated_by_the_reading():
    measurements = MinimalSense(State()).perceive(12.0)

    assert measurements == Measurements(perceived_at=12.0)


def test_no_measurements_when_the_sensor_gave_nothing():
    assert MinimalSense(State(), gives_nothing=True).perceive(0.0) is None


def test_a_sense_without_perceive_cannot_be_built():
    class ForgetfulSense(Sense):
        pass

    with pytest.raises(TypeError):
        ForgetfulSense(MagicMock(), State().robot, State().settings)
