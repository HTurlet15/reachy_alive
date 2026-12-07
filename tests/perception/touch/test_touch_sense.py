"""Unit tests for TouchSense, with a fake robot."""

from unittest.mock import MagicMock

from reachy_alive.perception.touch.touch_sense import TouchSense
from reachy_alive.state.settings import Settings

MEASURED_RAD = [-0.15, 0.20]  # [right, left]


def make_sense() -> tuple[TouchSense, Settings]:
    """Build a sense on a fake robot that measures MEASURED_RAD."""
    reachy_mini = MagicMock()
    reachy_mini.get_present_antenna_joint_positions.return_value = MEASURED_RAD
    settings = Settings()
    return TouchSense(reachy_mini, settings), settings


def test_the_measurements_hold_where_the_antennas_are():
    sense, _ = make_sense()

    measurements = sense.perceive(12.0)

    assert measurements.perceived_at == 12.0
    assert measurements.measured_rad == (-0.15, 0.20)


def test_an_antenna_switched_off_from_the_page_is_not_read():
    sense, settings = make_sense()
    settings.set_sense_enabled("touch.right", False)

    assert sense.perceive(0.0).measured_rad == (None, 0.20)


def test_each_antenna_is_named_after_the_touch_sense():
    sense, _ = make_sense()

    assert sense.names() == ["touch.right", "touch.left"]


def test_the_sense_runs_while_one_antenna_is_felt():
    sense, settings = make_sense()
    settings.set_sense_enabled("touch.right", False)

    assert sense.is_enabled() is True


def test_the_sense_stops_once_both_antennas_are_switched_off():
    sense, settings = make_sense()
    settings.set_sense_enabled("touch.right", False)
    settings.set_sense_enabled("touch.left", False)

    assert sense.is_enabled() is False
