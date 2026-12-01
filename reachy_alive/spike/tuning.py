"""Spike: every switch and setting of the tracking prototype, read live from tuning.json.

Edit tuning.json (in the folder the app runs from) and save: it applies within a second.
"""

import json
import logging
import threading
import time
from pathlib import Path

logger = logging.getLogger(__name__)

PATH = Path("tuning.json")

DEFAULTS = {
    "_doc": "Every switch starts off: the app behaves like v1.3.0. Edit, save, it applies in ~1 s.",
    # Already in the code (v1.3.0 values)
    "ALPHA": 0.5,
    "BETA": 0.4,
    "GATE_M": 0.3,
    "FOLLOW_THRESHOLD_DEG": 2.0,
    "FOLLOW_DURATION_S": 0.5,
    "LOOK_BELOW_FACE_DEG": 15.0,
    "FACE_HOLD_S": 4.0,
    "FACE_INTEREST_MAX_S": 10.0,
    "SPEECH_HOLD_S": 4.0,
    "APPEAR_AFTER_S": 0.4,
    "DISAPPEAR_AFTER_S": 1.0,
    "MAX_FACE_DISTANCE_M": 2.0,
    "VISION_PERIOD_S": 0.2,
    # D3d.2 two score thresholds (off: one threshold, 0.6, like the SDK)
    "TWO_THRESHOLDS": False,
    "FIND_SCORE": 0.75,
    "KEEP_SCORE": 0.6,
    # D3d.3 same face: while one is in view, only a face near it counts
    "SAME_FACE": False,
    "SAME_FACE_DEG": 15.0,
    # D3d.4 alignment: the pose measured IMAGE_AGE_S before the image arrived
    "ALIGN": False,
    "IMAGE_AGE_S": 0.08,
    # D3d.5 prediction
    "PREDICT": False,
    "LEAD_S": 0.3,
    # D3d.10 coast: a face unseen for COAST_AFTER_S, keep following where it was going
    "COAST": False,
    "COAST_AFTER_S": 0.25,
    "COAST_S": 0.8,
    "COAST_MAX_DEG": 12.0,
    # Speech holds attention only while a face is in view; no face: back to rest
    "SPEECH_NEEDS_FACE": False,
    # D3d.7 hysteresis: start re-aiming past START_DEG, keep going until under STOP_DEG
    "HYSTERESIS": False,
    "START_DEG": 4.0,
    "STOP_DEG": 1.0,
    # D3d.8 track on a crop around where the face should be, faster
    "CROP": False,
    "CROP_PX": 112,
    "TRACK_PERIOD_S": 0.067,
    # D3d.9 lens distortion corrected with the SDK's calibration
    "UNDISTORT": False,
    # Debug logs
    "LOG_IMAGES": True,
    "LOG_TRACKED": False,
    "LOG_REAIMS": True,
}

_lock = threading.Lock()
_values = dict(DEFAULTS)
_checked_at = 0.0
_mtime = None


def T(name: str):
    """Return the current value of a switch or setting."""
    _reload_if_changed()
    with _lock:
        return _values[name]


def _reload_if_changed() -> None:
    global _checked_at, _mtime, _values
    now = time.monotonic()
    if now - _checked_at < 0.5:
        return
    _checked_at = now
    mtime = None
    try:
        if not PATH.exists():
            PATH.write_text(json.dumps(DEFAULTS, indent=2) + "\n")
        mtime = PATH.stat().st_mtime
        if mtime == _mtime:
            return
        loaded = json.loads(PATH.read_text())
    except (OSError, ValueError) as error:
        if mtime != _mtime:  # once per save, not every half second
            logger.warning("SPIKE tuning.json unreadable, keeping the last values: %s", error)
            _mtime = mtime
        return
    with _lock:
        changed = {k: v for k, v in loaded.items() if k in DEFAULTS and _values.get(k) != v}
        _values = {**DEFAULTS, **{k: v for k, v in loaded.items() if k in DEFAULTS}}
        _mtime = mtime
    if changed:
        logger.info("SPIKE tuning: %s", changed)
