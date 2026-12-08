"""Unit tests for IdleManager."""

import logging
from unittest.mock import MagicMock

from reachy_alive.decision.idle_manager import IdleManager
from reachy_alive.state.state import State, StateSnapshot


def snapshot_with_interval(min_s: float, max_s: float) -> StateSnapshot:
    """A snapshot whose idle move interval is (min_s, max_s)."""
    state = State()
    state.settings.set_idle_move_interval_range_s(min_s, max_s)
    return state.snapshot()


def test_proposes_nothing_while_no_idle_move_is_due():
    manager = IdleManager([MagicMock()])

    assert manager.propose(snapshot_with_interval(100.0, 100.0), idle_for_s=0.0) is None


def test_proposes_one_of_its_idle_moves_once_due():
    idle_move = MagicMock()
    manager = IdleManager([idle_move])

    proposal = manager.propose(snapshot_with_interval(0.0, 0.0), idle_for_s=0.0)
    assert proposal.move_to_start is idle_move
    assert proposal.source == "idle"


def test_draws_the_delay_from_the_shared_interval():
    manager = IdleManager([MagicMock()])
    snapshot = snapshot_with_interval(40.0, 40.0)

    assert manager.propose(snapshot, idle_for_s=39.0) is None
    assert manager.propose(snapshot, idle_for_s=41.0) is not None


def test_a_new_interval_applies_from_the_next_idle_move():
    manager = IdleManager([MagicMock()])
    manager.propose(snapshot_with_interval(10.0, 10.0), idle_for_s=0.0)  # 10 s drawn

    changed = snapshot_with_interval(100.0, 100.0)

    assert manager.propose(changed, idle_for_s=11.0) is not None  # the 10 s drawn still applies
    assert manager.propose(changed, idle_for_s=11.0) is None  # 100 s from now on


def test_logs_which_idle_move_plays(caplog):
    idle_move = MagicMock()
    idle_move.name = "sneezing"
    manager = IdleManager([idle_move])

    with caplog.at_level(logging.INFO, logger="reachy_alive"):
        manager.propose(snapshot_with_interval(0.0, 0.0), idle_for_s=0.0)

    assert "Playing sneezing" in caplog.text
