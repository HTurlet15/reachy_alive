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
    controller -->|CommandedPose| facts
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
| Sensor settings | the ROS name when one exists | fixed facts about the sensor | `CameraInfo` |
| What a sense gave | `<Sense>Measurements` | everything from one reading, stamped with `perceived_at` | `VisionMeasurements` |
| One thing, one reading | `<Thing>Detection` | found once, in one reading | `FaceDetection` |
| One thing, over time | `<Thing>Track` | followed over several readings: position and speed | `FaceTrack` |
| What decision reads | `<Sense>Facts` | the store of one sense | `VisionFacts` |
| An order | `Proposal`, `LookAt`, a `Move` | shared, never redefined | |
| What was sent | `RobotCommand`, `CommandedPose` | shared, never redefined | |

Measurements hold only what the sensor gave. What the robot itself sent (the
`CommandedPose`, whether a move plays) reaches a detector separately:
`_detect(measurements, commanded_pose)`.

## Time

One clock: every time that crosses from one part to another is a raw
`time.monotonic()` reading. Two instants are subtracted directly.

- An instant ends in `_at`; a duration ends in `_s`.
- Instants come from two places: `now`, read once per tick by the loop, and
  `perceived_at`, read by a sense's thread **just before it asks its sensor**
  (`SenseManager`). Every other instant is a copy of one of them, named
  after its event: `face_appeared_at`, `speech_started_at`.
- The age of a fact is `now - perceived_at`.
- `t` only for time relative to a start, inside one mechanism: a move's
  `evaluate(t)` (the SDK's name), or hearing's detectors, which follow the
  sound's own clock (`time_listened_s`).
- No `_since`: a state that started is named after its start
  (`speech_started_at()`), and returns None while it isn't on.

## Frames

Four frames, each fixed to a physical part (as in ROS REP-103 and REP-105):

| Frame | Fixed to | Axes |
|---|---|---|
| `world` | the robot's base; origin at the neutral head | x forward, y left, z up |
| `head` | the head | same as `world` when the head is neutral |
| `camera` | the camera (optical frame) | z forward, x right, y down |
| `image` | the image | pixels, from the top left |

- A spatial field names its frame, then its unit: `position_world_m`,
  `point_camera_m`. A value in `_px` is always in `image`: `box_px`.
  `world` is never left implicit on a field in metres or radians.
- A transform is `T_<to>_<from>`: `T_world_head @ T_head_camera` is
  `T_world_camera`.
- A `LookAt` is a direction in `world` by definition (yaw left of the
  robot's front, pitch below level): its fields stay `yaw_rad`, `pitch_rad`.
- The head pose sent = the **look direction** (yaw, pitch, in `world`) + an
  **offset** written as if looking straight ahead (a move, breathing). There
  is no other frame.
- `frames.py` converts between frames. It takes and returns numbers and numpy
  arrays only, and imports nothing from this package: every layer may use it.
  Logic about faces stays with its user ("same face under 20°" in the
  detector).

## Kinds of value

| Kind | Means | Example |
|---|---|---|
| target | wanted | `target_yaw_rad` |
| commanded | sent to the robot | `commanded_pose` |
| measured | read from a sensor | `measured_rad` |
| estimated | deduced from several measurements | a `FaceTrack` |

The kind goes first, on variables that hold a physical quantity. Scores,
counts and booleans take none. Type names say the concrete thing
(`FaceDetection`, `FaceTrack`) rather than the kind.

## Units

Every number with a unit says it at the end of its name: `_m`, `_rad`,
`_deg`, `_s`, `_px`, `_hz`, `_db`. Angles are in radians in the code;
degrees only for settings a person tunes, named `_deg`.

## Code

- Docstrings say what the code does; the *why* goes in the commit message.
  Google style (`Args:` / `Returns:`), in English.
- Inline comments only when a line genuinely needs one. `TODO` only if
  actionable.
- Self-explanatory names. No abstraction without two real cases to justify it.
- Name what a condition checks: `head_still_rings = ...`, then
  `if strays_from_gravity and not head_still_rings:`. Keep methods that
  answer (`would_turn_on`, `is_expected`) apart from methods that change
  (`update`, `remember`).
- No noise words in class names (`Manager`, `Decider`, `Handler`) in new
  code: name the job.
- No comment repeating the file's path at the top.
- Conventional Commits, one short branch per topic. Docs change in the same
  pull request as the code they describe.

## Not applied yet

Today's names that break the rules above. Each pull request deletes its rows;
an empty table means the code follows its conventions.

| Today | Convention | Fixed by |
|---|---|---|
| `VisionFeatures`, `HearingFeatures`, `TouchFeatures`, `InertialFeatures` (`*_features.py`) | `<Sense>Measurements` (`*_measurements.py`), stamped by one shared base | PR 2 |
| `TouchFeatures.targets_rad`, `robot_moving_itself` in every features class | passed to detectors with the `CommandedPose`, not in the measurements | PR 2 |
| `SharedState` (`state/state.py`), holding facts, the robot's own state and the settings | `State`, with `RobotState` (`state/robot_state.py`) and `Settings` (`state/settings.py`) | PR 2 |
| `CommandedPose` in `state/state.py` | in `control/commands.py`, next to `RobotCommand` | PR 2 |
| `Face2D`, `ScoredFace` | `FaceDetection` (`box_px`, `score`) | PR 3 |
| `Face3D` (`x_m`, `y_m`, `z_m`), `TrackedFace` | `FaceTrack` (`position_world_m`, `velocity_world_m_s`) | PR 3 |
| `scored_face_detector.py` (not a `Detector`) | `face_finder.py` | PR 3 |
| face geometry in `GazeManager._direction_of` and `Face3D.angle_deg_to`, rotations in `HeadTrajectory` | `frames.py` | PR 3 |
| `HeadTrajectory.local_to_world` ("local" frame) | look direction + offset | PR 3 |
| `face_seen_since()`, `speaking_since()`, `antenna_pushed_since()` | `face_appeared_at()`, `speech_started_at()`, `antenna_push_started_at()` | PR 4 |
| `last_face_lost_at()` (stores when the face was last seen) | `last_face_seen_at()` | PR 4 |
| `GazeManager` (`decision/reflexes/gaze_manager.py`) | `FaceFollowingReflex`, `FaceAttention`, `HeadAim` (`face_following_reflex.py`) | PR 5 |
