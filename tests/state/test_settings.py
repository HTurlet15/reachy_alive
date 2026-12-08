"""Unit tests for Settings."""

import pytest

from reachy_alive.state.settings import DEFAULT_IDLE_MOVE_INTERVAL_RANGE_S, Settings


def test_idle_move_interval_starts_at_the_default():
    assert Settings().snapshot().idle_move_interval_range_s == DEFAULT_IDLE_MOVE_INTERVAL_RANGE_S


def test_set_idle_move_interval_replaces_the_pair():
    settings = Settings()
    settings.set_idle_move_interval_range_s(60.0, 90.0)
    assert settings.snapshot().idle_move_interval_range_s == (60.0, 90.0)


def test_set_idle_move_interval_rejects_min_above_max():
    settings = Settings()
    with pytest.raises(ValueError):
        settings.set_idle_move_interval_range_s(90.0, 60.0)
    assert settings.snapshot().idle_move_interval_range_s == DEFAULT_IDLE_MOVE_INTERVAL_RANGE_S


def test_every_sense_is_enabled_at_first():
    assert Settings().snapshot().is_sense_enabled("touch") is True


def test_a_sense_switched_off_stays_off_until_switched_back_on():
    settings = Settings()

    settings.set_sense_enabled("touch", False)
    assert settings.snapshot().is_sense_enabled("touch") is False

    settings.set_sense_enabled("touch", True)
    assert settings.snapshot().is_sense_enabled("touch") is True


def test_switching_a_sense_off_leaves_the_others_on():
    settings = Settings()
    settings.set_sense_enabled("touch", False)
    assert settings.snapshot().is_sense_enabled("vision") is True
