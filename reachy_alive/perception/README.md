# Perception

How the robot perceives: four senses read the sensors, and detectors turn
what they read into facts that decision reads. The first part of
this page shows how it works; the second, how to add a detector.

## What's in here

| File or folder | What it is |
|---|---|
| [`sense.py`](sense.py) | The contract every sense follows |
| [`measurements.py`](measurements.py) | What every sense's measurements start with: `perceived_at` |
| [`detector.py`](detector.py) | The contract every detector follows, and the tools detectors share |
| [`sense_manager.py`](sense_manager.py) | Runs each sense in its own thread, and hands its measurements to its detectors |
| [`hearing/`](hearing/README.md) | The microphones: how loud, whether someone speaks |
| [`inertial/`](inertial/README.md) | The inertial unit in the head: bumps |
| [`touch/`](touch/README.md) | The antennas: pushed or not |
| [`vision/`](vision/README.md) | The camera: faces, and tracking one |

What the facts are then used for: [`decision/`](../decision/README.md).

## How the senses work

```mermaid
flowchart LR
    sensor(["sensor<br/>(microphones)"]) --> sense["Sense<br/>(HearingSense)"]
    sense -->|"every reading"| measurements[/"Measurements<br/>(HearingMeasurements:<br/>how loud, 20 ms)"/]
    measurements --> detector["Detector<br/>(SuddenNoiseDetector)"]
    detector -->|"records"| facts[("state.hearing<br/>(HearingFacts)")]
    facts -->|"reads"| page["the app's page<br/>(Senses tab)"]
    facts -.->|"reads, later"| reflexes["reflexes"]
    page -->|"switches a sense off"| facts
```

Four words, from the sensor to the facts:

- A **sense** reads one sensor: the microphones, the camera, the inertial
  unit, the antennas. It only describes what it reads, never what it means.
- Its **measurements** are that description, for one reading: how loud a 20 ms
  frame of sound is, where the faces are. They go from hand to hand and
  are never stored.
- A **detector** reads the measurements of one sense and decides what they
  mean: a sudden noise, a bump. A sense can have several detectors; a
  detector reads one sense.
- A **fact** is what a detector records in the state: when the last
  sudden noise started, whether an antenna is pushed. Anyone can read it:
  the app's page today, the reflexes later.

The senses are fixed by the robot's hardware: there are four. Detectors
are open: anything you can tell from the measurements can become one.

# Making a detector

A detector is all you write: reading the sensors, timing each reading,
knowing when the robot is moving itself, switching a sense off from the
page are already handled. Step 1 sends you to the page of the sense you
build on.

## What the robot does with your detector

Each sense reads its sensor in its own thread and describes every reading
by its **measurements**: how loud a 20 ms frame of sound is, where the faces
are. The robot finds every `*_detector.py` file in a sense's folder, builds
the detector it holds, and hands it the measurements of every reading:

1. to `_detect`, the method you write, while the robot is still;
2. to `_on_disturbed` while it plays a move, or has just ended one: the
   robot then perceives itself. By default, those readings are ignored;
3. while the page has the sense switched off, it calls your `forget`
   instead.

Both methods also get `robot`, the robot's state for that reading: read
once, as a snapshot, so the whole reading is judged against one moment.

So you never read a sensor, start a thread or register anything: drop the
file in the right folder.

## Step 1 — Pick the sense

| Sense | Its page | Its measurements | A detector to copy |
|---|---|---|---|
| Inertial unit | [`inertial/README.md`](inertial/README.md) | `InertialMeasurements` | `bump_detector.py` (the simplest) |
| Touch | [`touch/README.md`](touch/README.md) | `TouchMeasurements` | `antenna_push_detector.py` |
| Hearing | [`hearing/README.md`](hearing/README.md) | `HearingMeasurements` | `sudden_noise_detector.py` |
| Vision | [`vision/README.md`](vision/README.md) | `VisionMeasurements` | `face_presence_detector.py` |

Each page says what the sense gives and what to watch out for. The fields
of the measurements are described in the sense's `*_measurements.py`.

## Step 2 — Name the fact

A detector says what happened; it never makes the robot do anything. What
it finds goes into the state, where decision reads it.
Each sense has its facts there: `state.hearing` holds `HearingFacts`,
written in `state/hearing_facts.py`.

Add your fact to its sense's facts: a `record_…` method your detector
calls, and a method that reads it back. Your detector is the fact's only
writer: say so in a comment above the methods, as the others do.

## Step 3 — Write the detector

`bump_detector.py` is the reference: copy its shape.

```python
from reachy_alive.perception.detector import Detector
from reachy_alive.perception.inertial.inertial_measurements import InertialMeasurements
from reachy_alive.state.inertial_facts import InertialFacts
from reachy_alive.state.robot_state import RobotSnapshot, RobotState


class YourDetector(Detector):
    """Spots …"""

    THRESHOLD = 2.5  # your settings, as class constants

    def __init__(self, facts: InertialFacts, robot: RobotState) -> None:
        super().__init__(facts, robot)
        self.forget()

    def forget(self) -> None:
        """Forget what is going on. Past events stay: they still happened."""
        ...

    def _detect(self, measurements: InertialMeasurements, robot: RobotSnapshot) -> None:
        """Record your fact if this reading shows it."""
        ...

    def _on_disturbed(self, measurements: InertialMeasurements, robot: RobotSnapshot) -> None:
        """Optional. The robot perceives itself now: ignored by default.

        Override it only to keep something up to date, such as a background
        level, never to record facts.
        """
```

`__init__` calls `forget()`: a new detector is one that just forgot, so the
starting state is written once.

## Step 4 — Try it

```bash
uv run pytest                        # checks the logic, no robot needed
uv run python reachy_alive/main.py   # the whole app, on a robot
```

Trying a detector on the robot means making it happen, again and again:
clap after clap, bump after bump. A test is faster: build the measurements by
hand, feed them to `update()`, and check what your fact received. It runs
in a second, without the robot, and gives the same answer every time.

```python
from unittest.mock import MagicMock

from reachy_alive.perception.inertial.bump_detector import BumpDetector
from reachy_alive.perception.inertial.inertial_measurements import InertialMeasurements
from reachy_alive.state.inertial_facts import InertialFacts
from reachy_alive.state.robot_state import RobotSnapshot, RobotState


def test_a_knock_is_a_bump():
    facts = MagicMock(spec=InertialFacts)
    detector = BumpDetector(facts, RobotState())  # a robot that never moved
    knock = InertialMeasurements(perceived_at=1.0, acceleration_m_s2=(0.0, 0.0, 14.0))
    detector.update(knock)
    facts.record_bump.assert_called_once_with(1.0)
```

`tests/perception/` has a test file for each detector to copy
from. A test isn't required in your pull request, but it is the quickest
way to tune your thresholds.

Then run the app: at startup, the logs list each sense's detectors. Check
yours is there.

## Things that will bite you

**Date facts with `measurements.perceived_at`, never `time.monotonic()`.** A
reading can reach your detector late; the time it was perceived is the
truth.

**`forget()` clears what is going on, not what happened.** An antenna
pushed is no longer known once touch is switched off; the last bump still
happened.

**The robot perceives itself.** Its moves shake the inertial unit, move
the antennas and the camera, and it hears its own motors: that is why
those readings go to `_on_disturbed`, not `_detect`.
