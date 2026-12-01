"""Spike: a short history of measured head poses, filled by the control loop."""

import threading
from collections import deque

import numpy as np

_lock = threading.Lock()
_poses: deque = deque(maxlen=150)  # 3 s at 50 Hz


def record(at: float, pose: np.ndarray) -> None:
    """Remember the pose measured at `at`."""
    with _lock:
        _poses.append((at, pose))


def at(t: float) -> np.ndarray | None:
    """The measured pose nearest t, or None if the history is empty or too far."""
    with _lock:
        if not _poses:
            return None
        when, pose = min(_poses, key=lambda p: abs(p[0] - t))
    return pose if abs(when - t) < 0.1 else None
