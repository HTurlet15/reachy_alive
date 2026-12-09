"""SenseManager: runs the robot's senses, and carries their measurements to the detectors.

A sense describes each reading of its sensor by its measurements. A detector reads
them and records facts. Neither knows the other: SenseManager carries the measurements.
Any `*_detector.py` file in a sense's folder is one of its detectors.
"""

import importlib
import inspect
import logging
import pkgutil
import threading
import time
from types import ModuleType

from reachy_mini import ReachyMini

from reachy_alive.perception import hearing, inertial, touch, vision
from reachy_alive.perception.detector import Detector
from reachy_alive.perception.hearing.hearing_sense import HearingSense
from reachy_alive.perception.inertial.inertial_sense import InertialSense
from reachy_alive.perception.sense import Sense
from reachy_alive.perception.touch.touch_sense import TouchSense
from reachy_alive.perception.vision.vision_sense import VisionSense
from reachy_alive.recorder import NullRecorder, Recorder
from reachy_alive.state.robot_state import RobotState
from reachy_alive.state.state import State

logger = logging.getLogger(__name__)


class SenseManager:
    """Owns the robot's senses, each in its own thread. Never drives the robot."""

    # A sense stuck in a call must not hang the app's shutdown.
    STOP_TIMEOUT_S = 1.0
    # How often a sense switched off checks whether the page switched it back on.
    OFF_CHECK_S = 0.2

    def __init__(
        self,
        reachy_mini: ReachyMini,
        state: State,
        recorder: Recorder | NullRecorder | None = None,
    ) -> None:
        """Build every sense, and find the detectors of each.

        Args:
            reachy_mini: Connected robot instance, only read.
            state: Each sense reads the settings; each detector reads the
                robot's state and writes its sense's facts.
            recorder: Records every sense's measurements, under the sense's
                name; records nothing by default.
        """
        self._recorder = recorder or NullRecorder()
        robot, settings = state.robot, state.settings
        # Each sense with its detectors, found in the sense's folder.
        self._senses = [
            (
                VisionSense(reachy_mini, settings, robot, state.vision),
                self.find_detectors(vision, state.vision, robot),
            ),
            (
                InertialSense(reachy_mini, settings),
                self.find_detectors(inertial, state.inertial, robot),
            ),
            (
                TouchSense(reachy_mini, settings),
                self.find_detectors(touch, state.touch, robot),
            ),
            (
                HearingSense(reachy_mini, settings),
                self.find_detectors(hearing, state.hearing, robot),
            ),
        ]
        self._threads: list[threading.Thread] = []

    def available_sense_names(self) -> list[str]:
        """Return what the page can switch off: each available sense, or its parts.

        A sense without its sensor, such as hearing without microphones, isn't
        run: there is nothing to switch, so the page isn't offered it.
        """
        names = []
        for sense, _ in self._senses:
            if sense.is_available():
                names += sense.names()
        return names

    def start(self, stop_event: threading.Event) -> None:
        """Start one thread per sense, each running run_sense until stop_event is set."""
        for sense, detectors in self._senses:
            sense_name = type(sense).__name__
            if not sense.is_available():
                logger.info("%s has nothing to read: not started", sense_name)
                continue
            logger.info("%s detectors: %s", sense_name, [type(d).__name__ for d in detectors])
            thread = threading.Thread(
                target=SenseManager.run_sense,
                args=(sense, detectors, stop_event, self._recorder),
                name=sense_name,
                daemon=True,
            )
            thread.start()
            self._threads.append(thread)

    def join(self) -> None:
        """Wait for every sense to stop, STOP_TIMEOUT_S at most each."""
        for thread in self._threads:
            thread.join(timeout=self.STOP_TIMEOUT_S)

    @staticmethod
    def find_detectors(sense_folder: ModuleType, facts, robot: RobotState) -> list:
        """Build each detector of a sense's folder, with the sense's facts and the robot's state.

        A detector is a class that inherits Detector, written in a
        `*_detector.py` file of that folder. A file that fails to load is skipped, so the
        other detectors still run.
        """
        detectors = []
        for file in pkgutil.iter_modules(sense_folder.__path__):
            if not file.name.endswith("_detector"):
                continue
            try:
                module = importlib.import_module(f"{sense_folder.__name__}.{file.name}")
                detectors += [
                    cls(facts, robot)
                    for _, cls in inspect.getmembers(module, inspect.isclass)
                    # cls.__module__: written in this file, not imported into it
                    if issubclass(cls, Detector) and cls.__module__ == module.__name__
                ]
            except Exception:
                logger.exception("%s can't be loaded: skipped", file.name)
        return detectors

    @staticmethod
    def run_sense(
        sense: Sense,
        detectors: list,
        stop_event: threading.Event,
        recorder: Recorder | NullRecorder | None = None,
    ) -> None:
        """Run a sense until stop_event is set, handing its measurements to its detectors.

        Each turn, while the page has the sense switched on: perceive, hand the
        measurements to every detector, then wait for the rest of its period_s(). Switched
        off, the sense isn't read, so it costs nothing, and its detectors forget
        what they knew: forgetting again changes nothing. A sense that fails is
        logged and stopped. A detector that fails is switched off, so the sense
        and the other detectors keep going.

        Args:
            sense: The sense to run.
            detectors: Each has update(measurements) and forget().
            stop_event: Set externally to stop the sense.
            recorder: Records each measurement, under the sense's name.
        """
        recorder = recorder or NullRecorder()
        try:
            while not stop_event.is_set():
                if not sense.is_enabled():
                    SenseManager._make_detectors_forget(detectors)
                    stop_event.wait(SenseManager.OFF_CHECK_S)  # wakes at once on stop
                    continue

                started_at = time.monotonic()
                measurements = sense.perceive(started_at)
                if measurements is not None:
                    recorder.record(sense.NAME, measurements)
                    SenseManager._update_detectors(measurements, detectors)
                elapsed_s = time.monotonic() - started_at
                stop_event.wait(max(0.0, sense.period_s() - elapsed_s))  # wakes at once on stop
        except Exception:
            logger.exception("%s failed: stopped", type(sense).__name__)

    @staticmethod
    def _update_detectors(measurements, detectors: list) -> None:
        """Hand the measurements of one reading to every detector, and switch off any that fails."""
        for detector in list(detectors):  # a copy: failing ones leave the list
            try:
                detector.update(measurements)
            except Exception:
                logger.exception("%s failed: switched off", type(detector).__name__)
                detectors.remove(detector)

    @staticmethod
    def _make_detectors_forget(detectors: list) -> None:
        """Make every detector forget what it knew, and switch off any that fails."""
        for detector in list(detectors):  # a copy: failing ones leave the list
            try:
                detector.forget()
            except Exception:
                logger.exception("%s failed: switched off", type(detector).__name__)
                detectors.remove(detector)
