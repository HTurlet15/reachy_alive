# Making a move

A **move** is one thing the robot does, from start to finish: a yawn, a
stretch, a hiccup. Everything around it is already handled: when it gets
triggered, how its sounds reach the robot, how it hands the robot back. All
you make is the motion itself.

This page is the path every move follows. Step 2 sends you to the page
for the way you build yours.

## What the robot does with your move

When the app starts, it uploads your move's sounds to the robot, once.
Then, when idle picks it or someone clicks it on the app's page, the app
plays it one pose per tick, and eases the robot back to neutral after it.

So you never clean up after yourself, and the next behavior always starts
from a known pose.

## Step 1 — Plan the move

Before touching anything, write down the phases. A move is a sequence of
distinct moments, each with its own motion and usually its own sound.

As an example, `yawning.py` has four phases:

| Phase | Motion | Sound |
|---|---|---|
| rise | head tilts up, antennas lower | inhale |
| hold | stays there | — |
| exhale | eases back down | the yawn itself |
| shake | head shakes side to side | waking up |

Knowing this list is most of the work. The rest is filling it in.

## Step 2 — Choose how to build the move

Three ways. Pick based on the move, not on what you already know.

- **Write it in code** → [`CODED_MOVES.md`](CODED_MOVES.md). Best when the motion is
  simple to describe: the head rises, holds, comes back. You control it
  exactly, and you can work without the robot in front of you.
- **Record it by hand** → [`MARIONETTE_MOVES.md`](MARIONETTE_MOVES.md). Best when the
  motion is organic and awkward to describe in numbers. You move the head
  by hand in the Marionette app, and it captures everything.
- **Both** → [`MIXED_MOVES.md`](MIXED_MOVES.md). Record the head, code the antennas.
  The answer when you run out of hands: the head needs your fingers, and
  the antennas need to move faster than you can manage at the same time.

Each way has a move you can copy:

| Way | Example | Where |
|---|---|---|
| Code | yawning (the reference), stretching | `yawning.py`, `stretching.py` |
| Marionette | hiccup | `hiccup-full` in the `HTurlet15/reachy-alive` dataset |
| Mixed | sneezing | `sneezing.py` |

## Step 3 — Make the sound first

Start here, not with the motion. Timing a move to a finished sound is far
easier than the other way round: a sound has a fixed length you can't
stretch, while a motion bends to fit.

[`../assets/sounds/README.md`](../assets/sounds/README.md) shows how to
make one — about ten minutes in the browser. Your path's page says how to
package it.

## Step 4 — Create the motion

Follow your path's page: [`CODED_MOVES.md`](CODED_MOVES.md),
[`MARIONETTE_MOVES.md`](MARIONETTE_MOVES.md) or [`MIXED_MOVES.md`](MIXED_MOVES.md).

## Step 5 — Try it

Your path's page says how to register the move in `main.py` and
`../scripts/try_move.py`. Then:

```bash
uv run pytest                            # checks the logic, no robot needed
uv run try-move your-move                # a move written in code or mixed
uv run try-move recorded hiccup-full     # a move recorded in Marionette
uv run try-move pollen boredom1          # one of Pollen's emotions
```

`try-move` eases the robot into neutral before your move and puts it back
to sleep after, so every run starts from the same state.

Once your move is registered in `main.py`, you can also run the whole app
and click it on the app's page (`http://localhost:8042`), to see it
between breaths, the way it will really play.

The button shows your move's **name**, its identifier in the logs and on
the page: lowercase words joined by hyphens. A move written in code gets it
from its class name (`DeepBreath` becomes `deep-breath`); a recorded move
from its recording (`hiccup-full`).

Expect several rounds of adjusting and watching. That's normal — the
values in `stretching.py` took a lot of passes.

## Things that will bite you

**Antennas jitter when perfectly vertical.** Neutral isn't `[0.0, 0.0]`,
it's `NEUTRAL_ANTENNAS_RAD` (~10° off). Start and end your antenna motion
there.

**Your move starts from neutral — keep it that way.** `set_target`
doesn't interpolate. Streaming it from a pose far away — the sleep pose
after a fresh boot, say — asks for a huge instant jump, which strains the
motors. The app and `try-move` make sure you start from neutral; don't
bypass them.

**Never send the head below z = -170 mm.** Below that, the robot's
inverse kinematics solver wedges permanently — it keeps accepting
commands and playing sounds while no longer moving, until the daemon is
restarted. The recorded moves `waiting`, `mini-deep-sleep` and
`toc-toc-toc` do this; don't use them
([pollen-robotics/reachy_mini#1417](https://github.com/pollen-robotics/reachy_mini/issues/1417)).

**Read no clock in a move.** `evaluate(t)` gets its time from the
`MotionGenerator`, which reads `time.monotonic()` once per tick. A move
that reads a clock itself falls out of step with the tick, and wall-clock
time (`time.time()`) can even jump backwards on a clock sync, mid-move.