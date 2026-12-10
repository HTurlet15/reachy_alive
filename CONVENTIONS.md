# Conventions

How to name things in Reachy Alive. Look here before naming a file, a class
or a value. Why the code is shaped this way: [ARCHITECTURE.md](./ARCHITECTURE.md).

Some names in the code don't follow these rules yet: they are listed at the
end, in [Not applied yet](#not-applied-yet), with the pull request that fixes
each one.

## The loop

Every behaviour follows the same path. A new sense writes its sense and its
detectors; a new reflex writes one reflex; everything after the `Proposal`
is shared.

```mermaid
flowchart LR
    subgraph perception["perception/ · one per sense"]
        direction TB
        sense["&lt;Sense&gt;Sense<br/>(VisionSense)"] -->|"&lt;Sense&gt;Measurements"| detector["&lt;Thing&gt;&lt;Event&gt;Detector<br/>(FacePresenceDetector)"]
    end
    subgraph state["state/"]
        facts[("&lt;Sense&gt;Facts<br/>(VisionFacts)")]
    end
    subgraph decision["decision/"]
        direction TB
        reflex["&lt;Name&gt;Reflex<br/>one per reflex"] -->|Proposal| selector["ActionSelector"]
    end
    subgraph control["control/ · shared"]
        direction TB
        generator["MotionGenerator"] -->|RobotCommand| controller["RobotController"]
    end
    detector -->|"a fact"| facts
    facts -->|"read"| reflex
    selector -->|"the chosen Proposal"| generator
    controller --> robot(["Reachy Mini"])
    controller -->|CommandedPose, MeasuredPose| facts
```

- A **detector** returns a **fact**: something true about the world ("a face
  is 21° left, 1.2 m away"). A **reflex** returns an **order**: what the
  robot should do ("look 21° left, in 0.3 s"). Anything that returns an order
  is in `decision/`, never in `perception/`.
- **Track** is perception: estimating where a thing is from several
  readings. **Follow** is action: turning the head after it. The head never
  "tracks".
- Perception and decision never import each other: they meet in `state/`.

## Files

| Layer | File | Holds |
|---|---|---|
| `perception/<sense>/` | `<sense>_sense.py` | the `Sense`: reads one sensor |
| | `<sense>_measurements.py` | what one reading gave |
| | `<thing>_<event>_detector.py` | one `Detector`; only real detectors match `*_detector.py` |
| `state/` | `<sense>_facts.py` | the facts of one sense, one writer each |
| `decision/reflexes/` | `<name>_reflex.py` | one reflex |
| root | `frames.py` | frame conversions only (below) |

## Data types: a closed list

A new sense picks its types from this list; a new reflex adds none.

| Stage | Name | Means | Example |
|---|---|---|---|
| Sensor settings | `<Sensor>Info`, as in ROS | fixed facts about the sensor | `CameraInfo` |
| What a sense gave | `<Sense>Measurements` | everything from one reading, stamped with `perceived_at` | `VisionMeasurements` |
| One thing, one reading | `<Thing>Detection` | found once, in one reading | `FaceDetection` |
| One thing, over time | `<Thing>Track` | tracked over several readings: position and speed | `FaceTrack` |
| What decision reads | `<Sense>Facts` | the store of one sense | `VisionFacts` |
| One part at one moment | `<Part>Snapshot` | a frozen record of one part of the state; the store writes a new one, `snapshot()` hands it out | `VisionSnapshot`, `StateSnapshot` |
| An order | `Proposal`, `LookAt`, a `Move` | shared, never redefined | |
| What was sent | `RobotCommand`, `CommandedPose` | shared, never redefined | |
| Where the body was | `MeasuredPose` | measured by the robot's motors, not by a sense | |

Measurements hold only what the sensor gave. What the robot itself was doing
(whether it moved itself, the last `CommandedPose`, where its head was) a
detector reads from the robot's state, given at construction like its facts:
`Detector(facts, robot)`. It asks it at the reading's instant:
`robot.is_moving_itself_at(t)`, `robot.measured_pose_at(t)`. A sensor switched off gives no reading: `None`.

A unit of work (a tick, a detection) takes one snapshot at its start and
passes it down: nothing below reads a store again.

## Time

One clock: every time that crosses from one part to another is a raw
`time.monotonic()` reading. Two instants are subtracted directly.

- An instant ends in `_at`; a duration ends in `_s`.
- Instants come from two places: `now`, read once per tick by the loop, and
  `perceived_at`, read by a sense's thread **just before it asks its sensor**
  (`SenseManager`), or set back to when the sensor read the world if it
  hands over an older reading (the camera: `IMAGE_AGE_S`). Every other instant is a copy of one of them, named
  after its event: `last_face_appeared_at`, `last_speech_started_at`.
- The age of a fact is `now - perceived_at`.
- A time counted from a start is a duration: `_s` (`time_listened_s`, how
  long hearing has listened).
- `last_` is the past, `is_` is the present. A `last_` fact is never
  cleared: it says what last happened (`last_speech_started_at`,
  `last_bump_at`, `last_face_track`), and is None only before the first
  time. Whether something is going on is a boolean: `is_speaking`,
  `is_face_in_view`. A fact is written by `record_<what happened>`
  (`record_speech_started(at)`, `record_face_seen(face)`).
- A fact is dated when it happened in the world (the `perceived_at` of its
  evidence), never when the detector became sure: a face appeared at its
  first sighting, not 0.4 s later. When a reflex needs the moment the
  detector became sure, the detector writes it as a second fact, named for
  it (`last_face_loss_confirmed_at` next to `last_face_track.perceived_at`).

## Frames

Four frames, each fixed to a physical part (as in ROS REP-103 and REP-105):

| Frame | Fixed to | Axes |
|---|---|---|
| `world` | the robot's base; origin at the neutral head | x forward, y left, z up |
| `head` | the head | same as `world` when the head is neutral |
| `camera` | the camera (optical frame) | z forward, x right, y down |
| `image` | the image | pixels, from the top left |

- A spatial value names its frame, then its unit: `position_world_m`,
  `point_camera_m`, `nose_image_px`, `yaw_world_rad`.
- A transform is `T_<to>_<from>`: `T_world_head @ T_head_camera` is
  `T_world_camera`.
- The head pose sent = the **look direction** (yaw, pitch, in `world`) + an
  **offset** written as if looking straight ahead (a move, breathing). There
  is no other frame.
- `frames.py` converts between frames. It takes and returns numbers and numpy
  arrays only, and imports nothing from this package: every layer may use it.
  Logic about faces stays with its user ("same face under 20°" in the
  detector).

## Kinds of value

| Kind | Means |
|---|---|
| target | wanted |
| commanded | sent to the robot |
| measured | read from a sensor |
| estimated | deduced from several measurements |

When two values of the same quantity meet in one place, each names its
kind, first: the push detector compares `commanded_rad` with `measured_rad`.
A value that meets no other of its quantity needs no kind: a `FaceTrack` is
the only face position in play.

## Units

Every number with a unit says it at the end of its name: `_m`, `_mm`,
`_rad`, `_deg`, `_s`, `_px`, `_hz`, `_db`, `_dbfs`, and rates with an
underscore for "per": `_m_s`, `_rad_s`, `_m_s2`.

## Code

- Docstrings say what the code does; the *why* goes in the commit message.
  Google style (`Args:` / `Returns:`), in English.
- Inline comments only when a line genuinely needs one. `TODO` only if
  actionable.
- Self-explanatory names: a class names its job. No abstraction without two
  real cases to justify it.
- Names that come from the SDK stay as the SDK writes them: `set_target`,
  `goto_target`, a move's `evaluate(t)`.
- Judge a name where it is called, not where it is defined:
  `if face_following.is_running:` reads as a sentence.
- One word per idea. A pair of thresholds that starts and ends something is
  `START_<quantity>` and `END_<quantity>` (`START_GAP_DEG`, `END_GAP_DEG`);
  a hook the base class calls on an event is `_on_<event>` (`_on_disturbed`).
- When the field has a word, use it: `transition`, `process_noise`, `gain`,
  `GATE` and `residual_m` in the Kalman filter, Silero's `CONTEXT_SAMPLES`.
- Name what a condition checks: `head_still_rings = ...`, then
  `if strays_from_gravity and not head_still_rings:`. Keep methods that
  answer (`would_turn_on`, `is_expected`) apart from methods that change
  (`update`, `remember`).
- No comment repeating the file's path at the top.
- Conventional Commits, one short branch per topic. Docs change in the same
  pull request as the code they describe.

## Not applied yet

Today's names that break the rules above. Each pull request deletes its rows;
an empty table means the code follows its conventions.

| Today | Convention | Fixed by |
|---|---|---|
| `offset_pose` in `HeadTrajectory.head_pose_at` and `frames.head_pose_world` | a transform says its frames (`T_<to>_<from>`) | a later pull request, once the offset's frame is decided |
