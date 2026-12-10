---
title: Reachy Alive
emoji: 🧠
colorFrom: red
colorTo: blue
sdk: static
pinned: false
short_description: A Reachy Mini that feels alive, even when idle.
tags:
 - reachy_mini
 - reachy_mini_python_app
 - robotics
 - vision
---

# Reachy Alive

[![tests](https://github.com/HTurlet15/reachy_alive/actions/workflows/tests.yml/badge.svg)](https://github.com/HTurlet15/reachy_alive/actions/workflows/tests.yml)

![Reachy Mini noticing a knock, a hand on its antenna, a clap and a face, each shown on the app's Senses tab](media/senses.gif)

Reachy Alive aims to turn a Reachy Mini into a real little desk companion.
It starts with a body that feels alive: the robot breathes, and every now
and then yawns, stretches, sneezes or hiccups — on its own, like a
creature, not on command. It also perceives: it feels a bump or an
antenna pushed, hears a sudden noise or someone speaking, sees a face.
And it looks at you: it turns to a face that appears, and follows it while
you hold its attention. Reflexes and deliberation come next, layered on a
control loop that never blocks.

**Want to add a move?** See [CONTRIBUTING.md](./CONTRIBUTING.md).

**Curious how it perceives?** See the
[perception layer](./reachy_alive/perception/README.md).

## Use it

In Reachy Mini Control, install Reachy Alive from the app store, then run
it. The robot starts breathing, and plays an idle move after 20 to 30
seconds of breathing. It needs a robot on version 1.13 or newer: update it from Reachy
Mini Control first.

While it runs, the app's page shows up next to Reachy Mini Control. From
there you can:

- **play any move on demand** — handy for a demo, or to try one without
  waiting for it;
- **set how long the robot waits between idle moves.** A new setting
  applies from the next idle move;
- **see what it perceives**, in the Senses tab, and switch a sense off,
  such as a faulty antenna.

Volume and microphone are set in Reachy Mini Control itself.

## What the robot does today

- **Breathes** continuously while idle.
- **Perceives**, through four senses:
  - inertial unit: a bump, a knock on it or on its table;
  - touch: an antenna pushed;
  - hearing: a sudden noise, like a clap, and someone speaking;
  - vision: a face in view, where it is, and how far.
- **Looks at you.** When a face appears, it turns its head toward it, and
  its body too for a large turn. It follows the face while it holds the
  robot's attention: up to 10 seconds in silence, longer while you talk.
  Then its head comes back over its body. No idle move plays while its
  attention is on a face.
- **Plays an idle move** at random intervals, from three kinds of moves:
  - written in code: `yawning`, `stretching`;
  - recorded by hand in Marionette: `hiccup`;
  - mixed — recorded head, coded antennas: `sneezing`;
  - plus a selection of Pollen's own emotions.
- Returns to neutral after every move, so the next one starts from a
  known pose.

Not yet: reflexes to a bump, a push or a noise, deliberation, memory.

## The layers

The code is four layers, one folder each, in the order a tick runs through
them. Perception and decision never talk directly: they meet in `state/`.

| Folder | Job | In it |
|---|---|---|
| `perception/` | Turns sensor readings into facts | The senses (inertial unit, touch, hearing, vision) and their detectors. **Implemented.** |
| `state/` | What the robot knows now | The senses' facts, what the robot is doing (`RobotState`), the settings (`Settings`). **Implemented.** |
| `decision/` | Proposes what to do, and chooses one | The reflexes (`reflexes/`), face following among them: looking at a face and following it while the robot's attention is on it. The `IdleManager`, which picks an idle move now and then from the moves in `moves/`. The `ActionSelector`, by priority. **Implemented.** Deliberation (`deliberation/`, an async cloud LLM call with timeout and fallback) and a mood that changes how the reflexes react: *planned.* |
| `control/` | Carries out the choice | The `MotionGenerator` and its trajectories (the move playing, breathing in between, where the head points and the body faces), and the `RobotController`, which sends each tick's pose and sounds to the robot. **Implemented.** |

Memory (what happened, how often, how long ago) will sit next to the facts,
in `state/`. *Planned.*

How it all fits together, the code map and what comes next:
[ARCHITECTURE.md](./ARCHITECTURE.md).

## Develop

You don't need a physical robot: everything runs in simulation. Setup is
detailed in [CONTRIBUTING.md](./CONTRIBUTING.md#set-up); in short:

```bash
uv sync                               # project environment, SDK, simulation
uv run reachy-mini-daemon --sim       # the simulated robot
uv run try-move sneezing              # play one move (2nd terminal)
uv run pytest                         # the test suite, no robot needed
```

Run the whole app on a robot (powered on, daemon toggled on in Reachy
Mini Control):

```bash
uv run python reachy_alive/main.py
```

While the app runs, its page is at `http://localhost:8042`. When it runs on
the robot, open `http://reachy-mini.local:8042` from your computer.

Record a session on the robot, then replay it through the vision detector on
your computer, without the robot (how it works: [ARCHITECTURE.md](./ARCHITECTURE.md#recording-a-session-replaying-it)):

```bash
REACHY_ALIVE_RECORD=crouch-fast uv run python reachy_alive/main.py   # writes recordings/crouch-fast.jsonl
uv run python -m reachy_alive.scripts.replay recordings/crouch-fast.jsonl   # a summary, and a CSV
```

### Good to know

- **Startup order.** The SDK starts the web server, then connects to the
  robot, then calls `run()`, where the routes are registered. The app's page
  is served before its routes exist, so it retries `GET /moves` (like
  `untilReady` in Pollen's conversation app).
- **Logging.** In SDK 1.11 to 1.13, only the daemon configures logging.
  `main.py`'s `__main__` block calls `basicConfig` (no `force`) and sets the
  `reachy_alive` logger to INFO; Reachy Mini Control never runs that block.
  Don't override other libraries' logging config.
- **Launcher logs.** Reachy Mini Control labels anything on stderr as ERROR,
  including uv's "Using Python … environment" lines. Not an error.

## License

[Apache-2.0](./LICENSE).
