"""Recorder: what the robot perceives and does, written to a file to replay it offline.

Like a ROS bag: it records at the boundaries, where data comes in (each
sense's measurements, in SenseManager) and goes out (the poses measured and
sent, and the moves, in RobotController). scripts/replay.py feeds a
recording back to the vision detector, without the robot.

Switched on at launch: REACHY_ALIVE_RECORD=<name> writes
recordings/<name>.jsonl, one JSON object per line. Switched off, a
NullRecorder takes its place and does nothing.
"""

import dataclasses
import json
import logging
import os
import queue
import threading
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

# The environment variable that switches recording on, and names the file.
RECORD_VARIABLE = "REACHY_ALIVE_RECORD"
RECORDINGS_DIR = Path("recordings")


class Recorder:
    """Writes one line per event to a JSON Lines file, from its own thread.

    record only puts the line in a queue: the control loop never waits for
    the disk, which can take far longer than a tick.
    """

    def __init__(self, path: Path) -> None:
        """Keep where to write; nothing is written before start.

        Args:
            path: The JSON Lines file to write, replaced if it exists.
        """
        self.path = path
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Open the file and start writing the lines recorded."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._thread = threading.Thread(target=self._write_lines, name="Recorder", daemon=True)
        self._thread.start()
        logger.info("Recording to %s", self.path)

    def record(self, kind: str, event) -> None:
        """Record one event: a dataclass (measurements, a pose) or a dict.

        Args:
            kind: What the event is: a sense's name, "measured_pose",
                "commanded_pose" or "move".
            event: Its fields, written under their names.
        """
        fields = dataclasses.asdict(event) if dataclasses.is_dataclass(event) else dict(event)
        self._lines.put(json.dumps({"kind": kind, **fields}, default=_to_json))

    def stop(self) -> None:
        """Write the lines still queued, and close the file."""
        if self._thread is None:
            return
        self._lines.put(None)
        self._thread.join()
        logger.info("Recording saved to %s", self.path)

    def _write_lines(self) -> None:
        """Write each line queued, until stop queues None."""
        with self.path.open("w") as file:
            while (line := self._lines.get()) is not None:
                file.write(line + "\n")


class NullRecorder:
    """Records nothing: what runs when recording is switched off."""

    def start(self) -> None:
        """Do nothing."""

    def record(self, kind: str, event) -> None:
        """Do nothing."""

    def stop(self) -> None:
        """Do nothing."""


def recorder_from_environment(environment=os.environ) -> Recorder | NullRecorder:
    """Return a Recorder if RECORD_VARIABLE names a recording, a NullRecorder otherwise."""
    name = environment.get(RECORD_VARIABLE)
    if not name:
        return NullRecorder()
    return Recorder(RECORDINGS_DIR / f"{name}.jsonl")


def _to_json(value):
    """Turn what json cannot write as it is into lists and numbers."""
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"Cannot record a {type(value).__name__}")
