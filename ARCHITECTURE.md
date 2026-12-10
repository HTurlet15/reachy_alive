# Architecture

Why the code is organized the way it is. To go further:

- to install or run the app, see the [README](./README.md);
- to write a move, see [moves/README.md](./reachy_alive/moves/README.md);
- to write a sense detector, see
  [perception/README.md](./reachy_alive/perception/README.md);
- to name a file, a class or a value, see [CONVENTIONS.md](./CONVENTIONS.md).

## The idea

A creature doesn't run one program. It breathes without thinking, flinches
before it understands, and sometimes stops to consider. Reachy Alive is
built the same way, as layers that share one body:

- **automatic**: breathing, idle moves and following a face, always running;
- **reflexes**: fast, local reactions that fire in milliseconds;
- **deliberation**: slow, considered responses that can take seconds.

One constraint shapes everything: **the robot must keep moving while it
thinks.** A cloud LLM call takes 1 to 3 seconds; written naively, the robot
would freeze and look dead, the exact opposite of the point. So the layers
never wait on each other, and none of them can stall the loop that moves the
robot.

## The map

The robot runs in a loop, 50 times a second. Each pass is a **tick**. What
the robot knows, about itself and the world, is kept as **facts** in
the **state** (`state/`): a face in view, when the last move ended.

Read the map from left to right, like one tick:

1. the decision-makers read one **snapshot** of the facts, taken once at the
   start of the tick, and **propose** what to do;
2. the selector **chooses** one proposal;
3. the generator **generates** this tick's command from it;
4. the controller **sends** the command to the robot;
5. the senses **perceive** what happened, and write new facts.

The state is drawn twice, but it is one: read on the left, written on
the right, read again on the next tick. The dashed boxes come later (see
[Where it's going](#where-its-going)).

```mermaid
flowchart LR
    stateRead[("State<br/>facts")]
    subgraph decide["1 · Propose"]
        direction LR
        page["the app's page"]
        idle["IdleManager<br/>decision"]
        face_following["FaceFollowingReflex<br/>decision/reflexes"]
        reflexes["reflexes<br/>decision/reflexes"]
        deliberation["deliberation<br/>decision/deliberation"]:::later
    end
    subgraph choose["2 · Choose"]
        selector["ActionSelector<br/>decision"]
    end
    subgraph generate["3 · Generate"]
        generator["MotionGenerator<br/>control"]
    end
    subgraph send["4 · Send"]
        direction TB
        controller["RobotController<br/>control"] --> robot(["Reachy Mini"])
    end
    subgraph perceive["5 · Perceive"]
        senses["the senses"]
    end
    state[("State<br/>facts")]

    stateRead -->|facts| decide
    decide -->|proposals| selector
    selector -->|a proposal| generator
    generator -->|a command| controller
    robot -->|readings| senses
    senses -->|facts| state
    controller -->|pose sent| state

    classDef later stroke-dasharray: 5 5,color:#888
```

## 1 · Propose

A **decision-maker** says what the robot should do. It never drives the
robot.

Each one builds a **`Proposal`**: a move to start, where to look
(`LookAt`), or both. A proposal is an order for one tick: it is passed on, never stored.

There are four sources of proposals today (the reflexes, face following,
idle moves, the page), of two natures. **Continuous** behaviours (face following,
breathing) last as long as their cause and propose only when it changes;
**brief** ones (a reflex, a move) react once, then end.

- **The reflexes** (`decision/reflexes/`): the `ReflexManager` asks
  each brief reflex, most urgent first, whether it reacts to a fact. None
  yet: the first is the grumble when an antenna is pushed.
- **Face following** (`decision/reflexes/face_following_reflex.py`): the
  `FaceFollowingReflex` looks at a face that appears, and follows it for as
  long as it holds the robot's attention. Being continuous, it is **ticked**:
  each tick it returns a `TickResult`, its order if any and whether it is
  running, the first step toward behaviour-tree nodes. Two parts, one job each:
  `FaceAttention` decides **when** (the face holds the attention while in
  view, and each sign of interest, speech while the face is in view, renews
  it); `HeadAim` decides **where** (a little below the face, re-aimed only
  once it moved enough, and along its path for a moment once it is unseen).
- **`IdleManager`** (`decision/`): once the robot has been idle for a
  while (breathing, and face following not running), it proposes an idle move, such as a yawn. The delay is drawn from
  the interval kept in the settings.
- **The app's page**: it proposes the move someone clicked. Its routes
  (`routes.py`) run in the web server's own thread: they put the proposal in
  a queue and answer at once. They also change the settings in
  the settings, such as the idle move interval or a sense switched off.

Deliberation will propose the same way.

## 2 · Choose

The **`ActionSelector`** (`decision/`) picks one proposal per
tick, or none:

- while a move or its way back to neutral is playing, it picks nothing, and
  asks nobody. Face following's timers compare times, not ticks: if its
  attention ends during a move, it lets go on the first tick after;
- otherwise, it picks by priority: a reflex first, then the page, then
  face following, then `IdleManager`, which it doesn't ask while face
  following is running. Face following is a continuous reflex: it gets its
  own slot, below the page.

It only chooses: it never builds a pose. To choose, it asks the generator
two questions: is a move playing (`MotionGenerator.is_move_playing`, exact
at now; the senses read another flag, `RobotState.is_move_playing`,
recorded as poses are sent), and how long has the robot been breathing. With
how long face following has not been running (its `TickResult.idle_for_s`),
that tells how long the robot has been idle, which `IdleManager` needs.

## 3 · Generate

The **`MotionGenerator`** (`control/`) turns the proposals chosen
into **trajectories**, and reads one command per tick from them: a pose,
and the sounds due. It never sends anything to the robot.

Each order in a proposal goes to its trajectory, which then follows it on
its own. Each tick, every trajectory is brought to now, the orders first,
then time; then the command is read from them:

- **`MoveTrajectory`**: the move playing, cut one pose per tick, then its
  way back to neutral from where it ended.
- **Breathing**, while no move plays.
- **`HeadTrajectory`** (`LookAt`): where the head points, easing in and
  out toward its target. Every pose is pointed there.
- **`BodyTrajectory`**: where the body faces. It has no order: it follows
  the head when the head goes far, more slowly, so the head leads.

A move is written facing the front; the generator turns every pose toward
where the robot looks. Until something proposes where to look, the robot
faces the front. Adding a new kind of order follows the same four steps:
the trajectory that remembers it, the line that hands it the order, what
time does to it, and its part in the command.

## 4 · Send

The **`RobotController`** (`control/`) runs the loop, in its own
thread. On every tick, it:

1. **reads** where the robot's body is, measured by its motors, and records
   it in the robot's state: the **measured pose** (`MeasuredPose`), kept
   for the last 3 s;
2. **decides**: takes one **snapshot** of the state (`state.snapshot()`),
   next to `now`, and asks the `ActionSelector` for a proposal with it;
3. **writes**: hands the proposal to the `MotionGenerator`, which returns
   this tick's command, sends the pose to the robot and the sounds to the
   `SoundPlayer`, and records the pose sent: the **commanded pose**
   (`CommandedPose`).

Read, decide, write: the loop of `ros2_control`.

It is the only part that drives the robot, and it never waits. Starting a
sound takes the robot 20 to 85 ms, so the `SoundPlayer` does it in its own
thread. The controller also records in the robot's state when a move plays and
when it ends: the senses read it.

## 5 · Perceive

Four senses run next to the loop, each in its own thread, started by
`SenseManager`: the inertial unit, touch (the antennas), hearing and vision.

- A **sense** reads its sensor, and gives what it measured in each reading:
  its **measurements**, only what the sensor gave.
- Its **detectors** turn those measurements into **facts** in the state: a
  bump, an antenna pushed, a sudden noise, a face in view.

While a move plays, and just after, the robot feels itself: its motors
shake the head and make noise. Each detector asks the robot's state
(`state.robot`) whether the robot was moving itself when a reading was
taken, and records nothing then.

The app's page shows the facts, and can switch a sense off. Face following reacts
to faces and speech; the reflexes come next. How a sense, its measurements and its detectors fit together:
[perception/README.md](./reachy_alive/perception/README.md).

## State

What the robot knows now, in `state/`: one part per writer. Each part keeps
its values in one frozen record, and a write builds a new one, so a reader
holds a picture that never changes. The writers (the detectors, the
`RobotController`, the routes) get the part they write; decision gets a
`StateSnapshot`, taken once per tick, as a PLC reads its inputs once per scan.

| Part | Holds | Written by |
|---|---|---|
| `state.vision`, `.hearing`, `.touch`, `.inertial` | what the senses perceived | their detectors |
| `state.robot` (`RobotState`) | whether a move is playing, when the last one ended, the last pose sent | the `RobotController` |
| `state.settings` (`Settings`) | the idle move interval, the senses switched off | the app's routes |

Orders never go there: a proposal is passed on and used once (see rule 4).

## Through the loop

Three stories, each followed file by file.

### Breathing, then an idle move

On most ticks, nobody proposes a move: the `MotionGenerator` returns the next
breathing pose, and the `RobotController` sends it to the robot. On
the next tick, the next pose.

Meanwhile, `IdleManager` has drawn a delay from the interval kept in
the settings (20 to 30 s by default, adjustable from the app's page), and
picks a move when it is due, say a yawn. Its sounds are already on the
robot: the app uploads every move's sounds once, when it starts. Once the
robot has been idle for that delay (breathing, as the `MotionGenerator`
counts it, and face following not running), it proposes the yawn.

The `ActionSelector` chooses the yawn, and the `MotionGenerator` cuts it into
ticks: each one carries its pose and the sounds due then, and the
`RobotController` sends it. Half a second of
way back to neutral follows, cut the same way. Then breathing resumes from
neutral, and the robot's idle time starts again from zero.

### Someone clicks "Sneezing"

- The page sends `POST /moves/sneezing/play`. The web server runs in its own
  thread: the route checks the name, puts a proposal in a queue, and answers
  at once. It never touches the robot.
- On the next tick, the `ActionSelector` finds the request and chooses the
  sneeze; the `MotionGenerator` cuts it into ticks. Breathing will start again from neutral
  after it.
- If several clicks arrive during one move, only the latest plays.
- From there, it goes like an idle move: played, its end recorded, then
  breathing again.

### Following a face, file by file

Someone comes into view, 20° to the left. Seven stops, in the loop's order;
`frames.py` does the geometry for three of them. The same story runs as a
test: `tests/stories/test_following_a_face.py`.

1. **`perception/vision/vision_sense.py`**, 5 times a second, in the
   vision thread: the face finder (YuNet) finds the face in the image.
   Once a face is in view, in a crop around where it is tracked, about 9
   times a second, and in the whole image only if the crop has no face. The
   sense gives `VisionMeasurements`: the face as a `FaceDetection`
   (`box`, `nose_image_px`, the eyes, `score`), the region searched
   (`roi`), the camera (`CameraInfo`),
   all stamped with `perceived_at`: when the camera took the image,
   `IMAGE_AGE_S` before it arrived.
2. **`perception/vision/face_presence_detector.py`**: its `FaceTracker`
   (`face_tracker.py`) predicts, associates and corrects. The nose goes from
   the image to the world (`frames.image_to_camera`, then
   `frames.camera_to_world` with the head pose measured when the image was
   taken), with its noise. The `FaceFilter`, a Kalman filter, smooths it into
   a `FaceTrack` (`position_world_m`, `velocity_world_m_s`). Once a face is
   in view, only a face inside the filter's gate counts: a phone held nearer
   doesn't take over. Seen without a break for `APPEAR_AFTER_S` (0.4 s), the
   face appears.
3. **`state/vision_facts.py`**: the detector writes a new `VisionSnapshot`:
   `is_face_in_view`, `last_face_appeared_at` and `last_face_track`, the
   `FaceTrack`.
4. **`decision/reflexes/face_following_reflex.py`**, on the next tick, in the
   loop's thread, from that tick's snapshot: `FaceAttention` sees a new
   appearance, and the attention starts. `HeadAim` aims 10° below the face (`frames.direction_of`), and
   returns a `LookAt(yaw_world_rad, pitch_world_rad, duration_s)`. The
   `FaceFollowingReflex` wraps it in a `Proposal`. On later ticks, it
   proposes again only once the face moved more than `FOLLOW_THRESHOLD_DEG`.
   If the face goes unseen for `COAST_AFTER_S` while still in view (it
   rose out of the image, say), `HeadAim` aims along its path, with the
   speed perception estimated (`FaceTrack.position_world_m_at`): this is
   coasting.
5. **`decision/action_selector.py`**: no move playing, no reflex, no page
   request: it chooses the proposal.
6. **`control/motion_generator.py`**: the `LookAt` goes to the
   `HeadTrajectory`, which turns toward it smoothly (`control/turn.py`).
   Each tick, the head pose is the breathing offset turned toward where the
   head looks (`frames.head_pose_world`); past the body's dead zone, the
   `BodyTrajectory` follows. The result is a `RobotCommand`.
7. **`control/robot_controller.py`**: it sends the command, and records the
   `CommandedPose` in `state.robot`; each tick, it also records the
   `MeasuredPose`, where the detector of step 2 finds the head pose of the
   image's instant (`robot.measured_pose_at(perceived_at)`).

When they leave, two waits follow one another, each in its layer:

```
3.0 s  last image with the face        fact: last_face_track.perceived_at = 3.0
3.2 s  first image without it          the detector starts counting
4.2 s  unseen for DISAPPEAR_AFTER_S    fact: last_face_loss_confirmed_at = 4.2 (perception: "I am sure")
       + HOLD_AFTER_FACE_LOST_S (0)    the attention ends (decision: "I stop looking")
```

`HeadAim` then sends the head back over the body, level. The loss has two
facts, each with its own time: when the face was last seen, and when the
detector was sure it had left (CONVENTIONS, Time).

If they stay in silence, the attention ends anyway `FACE_INTEREST_MAX_S`
(10 s) after the face **appeared**, not after the head turned: the robot
looks about 9.6 s. Speech with the face in view renews it.

### What never happens

Nothing calls a move directly, and no thread but the loop's drives the
robot. Sources only propose; one component chooses; one executes. That is
what lets reflexes and deliberation join later without touching the rest.

### Recording a session, replaying it

`REACHY_ALIVE_RECORD=<name> python -m reachy_alive.main` writes
`recordings/<name>.jsonl`: every sense's measurements (in `SenseManager`),
and the poses measured and sent and the moves (in `RobotController`), one
JSON object per line, written by the recorder's own thread so the loop never
waits for the disk. `python -m reachy_alive.scripts.replay recordings/<name>.jsonl`
feeds it to a real `FacePresenceDetector`, without the robot, and writes one
CSV row per image and a summary. Open loop: it judges what the detector
makes of the images the robot saw, not where a different detector would
have turned the head.

## Vocabulary

- **Tick**: one pass of the control loop, 50 per second.
- **Move**: one discrete thing the robot does, from start to finish: a yawn,
  a sneeze, a hiccup. In code, a `Move`, written as a `PhasedMove` or wrapped
  from a recording as a `LibraryMove`.
- **Idle move**: a move `IdleManager` picks on its own, between breaths.
- **Breathing**: the continuous motion between moves. It is not a move: it
  never ends.
- **Decision-maker**: a module that proposes what the robot should do.
  Today, `IdleManager` and the `FaceFollowingReflex`; later, more reflexes and
  deliberation. The app's page proposes too, through its routes.
- **Continuous and brief behaviours**: a continuous behaviour lasts as long
  as its cause, like breathing or following a face; a brief one reacts once
  and ends, like a startle or a move.
- **Attention**: someone holds the robot's attention while the robot
  follows their face and they still show interest. Decided by
  `FaceAttention`, not a fact.
- **Proposal**: what a decision-maker wants the robot to do, for one tick:
  a move to start, where to look, or both. Never stored.
- **LookAt**: an order in a proposal: where to look, left or right and up
  or down, and how long to take getting there. The head goes there; the
  body follows if the turn is large, and never tilts. An order is named as an imperative (`LookAt`, `move_to_start`); the
  state that follows it, as a noun.
- **Trajectory**: where a part of the robot is at each moment, from an
  order until its end: the head, the body, the move playing. The
  `MotionGenerator` keeps one per part; it never moves anything itself.
- **Command**: what the `MotionGenerator` returns for one tick, read from
  the trajectories at that tick, and the `RobotController` sends: a pose,
  and the sounds due.
- **State** (`State`): what the robot knows now, any module may read it:
  the senses' facts, what the robot is doing, the settings. Orders never go there.
- **Commanded pose** (`CommandedPose`): what the robot is doing itself,
  kept as a fact so the senses can tell its own motion and sounds from the
  world's: the pose sent, and when. Whether a move is playing, waking up
  included, is kept next to it in `RobotState`.
- **Measured pose** (`MeasuredPose`): where the robot's body really was,
  measured by its motors (the robot measuring itself, not a sense measuring
  the world). `RobotState` keeps the last 3 s, so a detector can place a
  reading with the head pose of its instant: `measured_pose_at(t)`.
- **Sense**: reads one of the robot's sensors in its own thread, and gives
  what it measured in each reading, its **measurements**, such as how loud
  a frame of sound is. It never says what they mean, and never drives the
  robot.
- **Detector**: reads the measurements of one sense, and records what they
  mean as a fact in the state, such as a sudden noise. It asks the robot's
  state whether a reading was disturbed by the robot's own motion.
- **The app's page**: the web page the app serves. It shows up next to
  Reachy Mini Control while the app runs, or at `http://localhost:8042`.

## Code map

```
reachy_alive/
├── main.py               Builds every part and wires them together; lists the idle moves.
├── routes.py             HTTP routes behind the app's page: moves, settings, and what the senses perceive.
├── frames.py             Frame conversions (camera to world, and back), numbers only; every layer may use it.
├── recorder.py           Records a session (measurements, poses, moves) to replay it offline, like a ROS bag.
├── perception/           The senses and their detectors: sensor readings into facts. Its README: how to add a detector.
├── state/                What the robot knows now: the senses' facts (one *_facts.py each), RobotState, Settings, and State, the box that holds them.
├── decision/             Proposing and choosing: the reflexes (reflexes/, face following among them), IdleManager, the ActionSelector.
├── control/              Carrying it out: the MotionGenerator and its trajectories, commands, the RobotController and its SoundPlayer.
├── moves/                The Move contract (base.py), the coded moves, and the guides to write one.
├── static/               The app's page: HTML, JavaScript, CSS.
├── assets/sounds/        Move sounds, next to the presets that made them.
└── scripts/              Developer tools: try-move, and replay (a recording through the vision detector).
tests/                    Mirrors the package. Runs without a robot, on every pull request.
```

Each package's `__init__.py` says, in a few lines, what the package is for.

## Rules

**1. The control loop never blocks.** Anything slow runs outside it: the web
server has its own thread, sounds start from the `SoundPlayer`'s, and
deliberation will be asynchronous. The loop
keeps moving the robot while the rest thinks.

**2. One component executes.** Only the `RobotController` drives the robot,
from the loop's thread; its `SoundPlayer` only starts the sounds it is handed. Moves only describe themselves. Reading a sensor isn't driving: the senses
read the robot from their own threads.

**3. One component chooses.** Decision-makers only propose; the
`ActionSelector` alone decides what runs each tick. When one proposal wins
over another, the loser isn't consulted, and nothing tells it: it proposes
again on a later tick if it still wants to.

**4. Facts go in the state, orders travel as commands.** A fact stays
readable by anyone, at any time; an order is executed once. Every part of
the state has one owning module that writes it; the others only read.

**5. Moves describe; they don't drive.** A move written in code computes its
pose from the time elapsed, and the loop sends it. Rhythms are in seconds,
never in ticks, so a move doesn't depend on how fast the loop runs.

**6. Moves are registered by hand, in `main.py`; detectors are found in
their sense's folder.** A move drives the robot: each line in `main.py` is
a move someone reviewed. What review can't catch by eye, tests do:
`test_pose_contract.py` samples every coded move and fails on a pose that
breaks the contract or sends the head out of reach. A detector only records
facts, so adding one is adding its `*_detector.py` file, and its fact in
`state/<sense>_facts.py`. If it needs something its sense doesn't measure
yet, the sense and its measurements change too.

**7. Dependencies are explicit, never global.** Anything with a side effect
when built, such as downloading a move library, is built in `main.py` and
passed down. A plain import never downloads anything, not even during tests.

**8. Four layers, one folder each, named after their job.** `perception/`
turns sensor readings into facts; `state/` keeps the facts; `decision/`
proposes and chooses; `control/` carries out the choice. Perception and
decision never import each other: they meet in `state/`. `frames.py`, below
every layer, converts between frames and knows none of our types. Inside
`decision/`, fast, local and synchronous goes to `reflexes/`; slow, remote
and asynchronous will go to `deliberation/`. Reacting to a face can mean
both: a startle belongs in the first, a greeting in the second. Sorting by
speed rather than by topic keeps anything that can block out of the loop.

## Decisions

Settled, with their reasons: a change here needs a new reason, not the old
question asked again.

- **The robot doesn't stare at whoever is there.** Following a face is a
  reflex with an end: the face must hold the robot's attention, renewed by
  speech, and never more than `FACE_INTEREST_MAX_S`. A robot that follows
  everyone by default reads as a security camera, not a creature.
- **The robot faces a direction; everything plays toward it.** A
  decision-maker proposes where to look (`LookAt`) in its `Proposal`, once,
  like a move to start; the `MotionGenerator` keeps where the head points
  (left or right, up or down) and where the body faces, and points every
  pose by them, breathing, moves and the way back alike. A glance turns the
  head alone; a large turn brings the body along at once, slower, so the
  head leads. Looking somewhere is not a move: an annoyed reflex must not
  end up complaining at the wall.
- **Volume and microphone stay in Reachy Mini Control.** They are robot-wide
  settings the daemon persists across apps; the app never changes them.
- **One word: "move".** Code, routes and docs say "move", like the SDK; idle
  code says "idle move".
- **Folders are the four layers, named after their job; files say plainly
  what they do.** `perception/`, `state/`, `decision/`, `control/`, and
  `frames.py` below them (numbers only). No biology in folder, file or class
  names: the nervous-system analogy shaped the design and lives in the
  articles, not in the code (changed on 6 Dec 2026, after a maintainer
  review: readers needed a glossary to find a file).
  No `MixedMove` base class until a second mixed move.
- **A new idle move interval applies from the next idle move**, not
  immediately: the delay already drawn still runs.
- **A fact enters the state only with a planned reaction that uses it.**
  Raw signal (images, sound) never does: it stays inside its sense.
- **Moves are registered by hand; detectors are found in their sense's
  folder.** A move drives the robot, a detector only records facts.
- **Habituation belongs to the reflexes, not the detectors.** A detector
  says what happened; a reflex decides whether it's worth reacting to. It
  moves out of `SuddenNoiseDetector` in sprint D.
- **`SuddenNoiseDetector.START_HEIGHT_DB` stays at 30 dB.** Checked on
  recordings (quiet room, TV, speech; `spike/senses`, `spike/NOTES.md`): no
  threshold separates a clap from a TV scene change or a first word.

## Internals

How some parts work, and why, where the code alone doesn't say it.

- **Sound upload.** When the app runs on a laptop against the Wireless robot
  (WebRTC backend), playing a local file uploads it over HTTP first, freezing
  the move. On the robot itself, the local backend has no `upload_sound` and
  reads files from disk. So the app makes every sound playable once, at
  startup: `upload_sounds()` (`moves/robot_sounds.py`) returns a table from
  each local path to what `play_sound()` takes, and the `SoundPlayer`
  (`control/sound_player.py`) holds it. `play_sound()` returns only once the
  sound has started (20 to 45 ms on the robot, 55 to 85 ms from a laptop,
  #82): the `SoundPlayer` calls it from its own thread, never the loop.
  Moves never upload: they only list their `sound_cues`. The daemon
  keeps uploads in `/tmp/reachy_mini_sounds/`, by file name alone, until it
  restarts (its `routers/media.py`, SDK 1.13): no two moves may share a sound
  file name (a test checks it). A failed upload stops the app at startup.
- **Startup order.** The SDK starts the web server, then connects to the
  robot, then calls `run()`, where the routes are registered. The app's page
  is served before its routes exist, so it retries `GET /moves` (like
  `untilReady` in Pollen's conversation app).
- **Hearing never stops recording.** Over WebRTC, the SDK's
  `stop_recording()` does nothing (pollen-robotics/reachy_mini#1508), so
  `HearingSense` starts recording at its first reading and never stops. A gap
  of more than 0.5 s between readings means the page switched hearing off:
  the sound queued meanwhile is dropped, or it would read as a sudden noise.
- **Logging.** In SDK 1.11 to 1.13, only the daemon configures logging. `main.py`'s
  `__main__` block calls `basicConfig` (no `force`) and sets the
  `reachy_alive` logger to INFO; Reachy Mini Control never runs that block.
  Don't override other libraries' logging config.
- **Launcher logs.** Reachy Mini Control labels anything on stderr as ERROR,
  including uv's "Using Python … environment" lines. Not an error.

## Where it's going

The dashed boxes of [the map](#the-map) are what comes next.

**Done: v1.** The decision/execution split: decision-makers propose, the
`ActionSelector` chooses, the `RobotController` executes. Idle moves of all
three kinds (coded, recorded in Marionette, mixed), a stable Move contract,
contributor guides, CI. The app's page plays any move on demand and sets the
idle move interval. The app is published on its Hugging Face Space and in
Reachy Mini Control's app store.

**Done: senses.** `perception/` gives the robot four senses (inertial
unit, touch, hearing, vision), whose detectors record timestamped facts in
the state: a bump, an antenna pushed, a sudden noise, a face in view.
Nothing reacted yet at that stage: the robot still just breathed, and the
app's page showed what it perceives, with a switch for each sense. Each fact is there for a
reaction planned below; raw signal (images, sound) stays inside its sense.

**Done: an interruptible body.** Moves run tick by tick: the
`MotionGenerator` cuts each one into a pose per tick, and could stop it on any
tick. Sounds start from their own thread, so the control loop never waits.
Nothing new shows: the robot behaves as before, with fewer freezes.

**Next: reflexes.** `decision/reflexes/`: fast, local reactions to the senses' facts,
which interrupt whatever the robot is doing. The `ActionSelector` puts
reflexes first. Innate triggers only, two of them to start. The milestone
the project is built for: the robot perceives and reacts, without waiting
on anything slow. It starts with a direction to face: every move, and
breathing, played toward it; the head gets there first, the body after,
slower. Face following decides where to look; the `MotionGenerator` turns the
robot there smoothly.

**Then: deliberation.** `decision/deliberation/`: an asynchronous cloud LLM
call, with a timeout and a fallback. This is what decides to *look at*
someone, rather than reflexively glance.

**Then: arbitration.** Three decision-makers competing for one body: the
`ActionSelector` becomes a behavior tree.

**Later: memory.** Next to the facts, in `state/`: deliberation writes what it judged, the
reflexes read it back in milliseconds. The robot's fast reaction becomes
right because it was slow once.
