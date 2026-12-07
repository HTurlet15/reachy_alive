"""Unit tests for BodyTrajectory: the body follows the head when it goes far."""

import math

import pytest

from reachy_alive.control.body_trajectory import BodyTrajectory
from reachy_alive.control.head_trajectory import HeadTrajectory
from reachy_alive.decision.proposal import LookAt

NEAR = math.radians(15)  # inside the dead zone
FAR = math.radians(45)  # beyond it


def head_going_to(yaw_rad, duration_s=1.0):
    """A head trajectory that set off at 0 s toward yaw_rad."""
    head = HeadTrajectory()
    head.set_target(
        LookAt(yaw_world_rad=yaw_rad, pitch_world_rad=0.0, duration_s=duration_s), now=0.0
    )
    return head


def test_it_starts_facing_the_front():
    assert BodyTrajectory().yaw_world_rad_at(now=5.0) == 0.0


def test_a_glance_inside_the_dead_zone_leaves_the_body_where_it_is():
    body = BodyTrajectory()

    body.follow_head(head_going_to(NEAR), now=0.0)

    assert body.yaw_world_rad_at(now=10.0) == 0.0


def test_beyond_the_dead_zone_the_body_turns_there_slower_than_the_head():
    body = BodyTrajectory()

    body.follow_head(head_going_to(FAR, duration_s=1.0), now=0.0)

    assert 0.0 < body.yaw_world_rad_at(now=1.0) < FAR  # the head has arrived, the body not yet
    assert body.yaw_world_rad_at(now=BodyTrajectory.SLOWER_THAN_HEAD) == pytest.approx(FAR)


def test_following_the_same_target_again_does_not_restart_the_turn():
    body = BodyTrajectory()
    head = head_going_to(FAR)
    body.follow_head(head, now=0.0)
    halfway = body.yaw_world_rad_at(now=0.75)

    body.follow_head(head, now=0.75)

    assert body.yaw_world_rad_at(now=0.75) == pytest.approx(halfway)
    assert body.yaw_world_rad_at(now=BodyTrajectory.SLOWER_THAN_HEAD) == pytest.approx(FAR)


def test_a_new_far_target_mid_turn_keeps_the_body_s_speed():
    body = BodyTrajectory()
    body.follow_head(head_going_to(FAR), now=0.0)
    step_s = 0.02
    before = body.yaw_world_rad_at(now=0.75 - step_s)
    at = body.yaw_world_rad_at(now=0.75)

    farther = HeadTrajectory()
    farther.set_target(LookAt(yaw_world_rad=2 * FAR, pitch_world_rad=0.0, duration_s=1.0), now=0.75)
    body.follow_head(farther, now=0.75)

    assert body.yaw_world_rad_at(now=0.75 + step_s) - at == pytest.approx(at - before, rel=0.1)
