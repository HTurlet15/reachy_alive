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
[sensory cortex](./reachy_alive/brain/sensory_cortex/README.md).

## Use it

In Reachy Mini Control, install Reachy Alive from the app store, then run
it. The robot starts breathing, and plays an idle move every 20 to 30
seconds. It needs a robot on version 1.13 or newer: update it from Reachy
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
  Then it looks ahead again. No idle move plays while someone holds its
  attention.
- **Plays an idle move** at random intervals, from three kinds of moves:
  - written in code: `yawning`, `stretching`;
  - recorded by hand in Marionette: `hiccup`;
  - mixed — recorded head, coded antennas: `sneezing`;
  - plus a selection of Pollen's own emotions.
- Returns to neutral after every move, so the next one starts from a
  known pose.

Not yet: reflexes to a bump, a push or a noise, deliberation, memory.

## The body map

The code is organized like a nervous system. The folders in `brain/` are named after brain regions,
 and code goes wherever its speed fits, as in the brain: a reflex
that must fire in milliseconds goes to `brainstem/`, a considered response
that can take seconds goes to `prefrontal_cortex/`. A face appearing can
trigger both — a startle, then a greeting — and they live in different
folders. What carries the orders to the robot lives in `spinal_cord/`,
outside the brain, as in a body. What no organ does (`shared_state.py`,
`routes.py`) takes plain names: the metaphor is kept for what has a
biological sense.

| Module | Biological analogy | Role in the code |
|---|---|---|
| `brainstem/` | Automatic regulation and reflexes — breathing, posture, orienting, startle | Occasional idle moves. The gaze (`gaze/`): looking at a face, and following it for as long as it shows interest. The reflexes (`reflexes/`): brief reactions, the first one to come. **Implemented.** |
| `basal_ganglia/` | Picks one action among those competing | The `ActionSelector`: which move starts next, by priority. **Implemented.** |
| `cerebellum/` | Turns a chosen action into a smooth, timed movement | The `MotionGenerator` and its trajectories: the move playing and its way back to neutral, breathing in between, where the head points and where the body faces. **Implemented.** |
| `sensory_cortex/` | Turns raw signal into percepts | The senses — inertial unit, touch, hearing, vision — and their detectors, writing facts to `SharedState`. **Implemented.** |
| `amygdala/` | Emotion: makes a reaction stronger or weaker | A mood built from the facts, that changes how the reflexes react. *Planned.* |
| `prefrontal_cortex/` | Deliberation, personality | Async cloud LLM call, with timeout and fallback. *Planned.* |
| `hippocampus/` | Episodic memory | What happened, how often, how long ago. *Planned.* |
| `spinal_cord/` (outside `brain/`) | Carries the orders to the muscles | The `RobotController` and its `SoundPlayer`: send each tick's pose and sounds to the robot. **Implemented.** |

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

## License

[Apache-2.0](./LICENSE).
