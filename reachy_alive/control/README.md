# Control

Carrying out what decision chose: trajectories, one command per tick, and
the robot itself. Control never decides what to do; it only turns the
chosen proposal into motion. The big picture: [ARCHITECTURE.md](../../ARCHITECTURE.md#3--generate),
sections "3 · Generate" and "4 · Send".

## What's in here

**The loop**: the only part of the app that drives the robot.

| File | What it is |
|---|---|
| [`robot_controller.py`](robot_controller.py) | The control loop, 50 ticks a second: reads where the body is, asks decision and the `MotionGenerator`, sends the command |
| [`motion_generator.py`](motion_generator.py) | Turns the proposal chosen into trajectories, and one command per tick |
| [`commands.py`](commands.py) | The `RobotCommand` the generator hands to the controller, one per tick |

**Trajectories**: where each part is at each moment.

| File | What it is |
|---|---|
| [`head_trajectory.py`](head_trajectory.py) | Where the head points, on its way to its target |
| [`body_trajectory.py`](body_trajectory.py) | Where the body faces, following the head when it turns past `FOLLOW_DEAD_ZONE_DEG` |
| [`move_trajectory.py`](move_trajectory.py) | The move playing at each moment, then its way back to neutral |
| [`turn.py`](turn.py) | A turn from one angle to another: slow, fast, then slow |

**Always on**

| File | What it is |
|---|---|
| [`breathing.py`](breathing.py) | The pose the robot holds between moves |

**Sound**

| File | What it is |
|---|---|
| [`sound_player.py`](sound_player.py) | Starts the robot's sounds in its own thread, so the loop never waits |

## Watch out for

- **Sounds are uploaded once, at startup.** When the app runs on a laptop
  against the Wireless robot (WebRTC backend), playing a local file uploads
  it over HTTP first, freezing the move. On the robot itself, the local
  backend has no `upload_sound` and reads files from disk. So the app makes
  every sound playable once, at startup: `upload_sounds()`
  (`moves/robot_sounds.py`) returns a table from each local path to what
  `play_sound()` takes, and the `SoundPlayer` holds it. `play_sound()`
  returns only once the sound has started (20 to 45 ms on the robot, 55 to
  85 ms from a laptop, #82): the `SoundPlayer` calls it from its own thread,
  never the loop. Moves never upload: they only list their `sound_cues`.
  The daemon keeps uploads in `/tmp/reachy_mini_sounds/`, by file name
  alone, until it restarts (its `routers/media.py`, SDK 1.13): no two moves
  may share a sound file name (a test checks it). A failed upload stops the
  app at startup.
