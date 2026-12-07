# Contributing to Reachy Alive

Thanks for your interest! Reachy Alive aims to turn a Reachy Mini into a
real little desk companion. This page explains what we accept, how to set
up, and how to propose your work.

## What we accept for now: idle moves

A companion starts with a body that feels alive, so that's where we
begin. An **idle move** is something you do without noticing: a yawn, a stretch,
a sneeze, a hiccup. Nobody decides to hiccup. These moves come on their
own, at random, and that's exactly what makes a creature look alive
rather than programmed. In the code, they live in `moves/`; the
`IdleManager`, which picks one now and then, lives in `decision/`, next to
the reflexes: the part that runs without thinking.

So a good idle move is:

- **involuntary**: something the robot does, not something it chooses
  to do (waving hello is not an idle move);
- **self-contained**: it starts and ends at rest, and doesn't react to
  anything around it;
- **short**: a few seconds, so it punctuates the robot's idle time
  without taking it over.

The robot now perceives too: its senses and their detectors turn what
it feels, hears and sees into facts (see the
[perception layer](reachy_alive/perception/README.md)). New
detectors will be welcome once the robot reacts: a fact only matters when
something uses it, and reactions come next. Bug fixes are welcome anytime.

Before naming a file, a class or a value, read
[CONVENTIONS.md](CONVENTIONS.md): one page, the same rules everywhere.

## Set up

You don't need a physical robot: everything runs in simulation.

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/),
   which manages the project's Python and dependencies.
2. On Linux, install the system requirements listed in Pollen's
   [installation guide](https://huggingface.co/docs/reachy_mini/SDK/installation)
   (GStreamer). The Python side is handled by the next step.
3. Clone this repository and, from its folder, run:

   ```bash
   uv sync
   ```

   This creates a `.venv/` for the project, with the app, the Reachy Mini
   SDK, the MuJoCo simulation and pytest. There's nothing to activate:
   prefix commands with `uv run`, and they run in that environment.

4. Start the simulated robot, then play a move from a second terminal:

   ```bash
   uv run reachy-mini-daemon --sim
   uv run try-move yawning
   ```

> **The simulation crashes on start under Linux?** If you're in a Wayland
> session, it's likely a MuJoCo/GLFW bug
> ([google-deepmind/mujoco#1693](https://github.com/google-deepmind/mujoco/issues/1693)),
> not a Reachy Mini one. Forcing X11 works around it:
>
> ```bash
> env -u WAYLAND_DISPLAY GDK_BACKEND=x11 uv run reachy-mini-daemon --sim
> ```

> **Testing on a real robot?** `uv.lock` pins the SDK version used for
> development. If your robot's daemon runs another version, align the
> two first (`uv lock --upgrade-package reachy-mini`): a mismatch can
> crash the daemon without a clear error.

## Make your move

Everything is in [`reachy_alive/moves/README.md`](reachy_alive/moves/README.md):
planning the move, choosing between code, Marionette or both, making
its sound, and trying it. Each method has an example to copy.

**Keep the robot's voice.** Pollen's own sounds were made with a slide
whistle, and every sound here stays in that family: a round, sustained
tone that glides. Start from the shared preset, as explained in
[`reachy_alive/assets/sounds/README.md`](reachy_alive/assets/sounds/README.md),
so your move sounds like the same robot as the others.

## If your move uses a Marionette recording

Record it in your own Hugging Face dataset, and give the dataset and move
names in your pull request. Before merging, the maintainer copies the
recording into the project's dataset, `HTurlet15/reachy-alive`.

`main.py` only ever loads recordings from the project's dataset — never
from a contributor's. That way, the app doesn't break if a personal
dataset is renamed, made private or deleted.

## The pull request

When you open it, GitHub fills in a template with a checklist for moves:
go through it before asking for a review. The tests also run
automatically on every pull request, and it can only be merged once
they pass.

- **One move per pull request.**
- **Attach a short video** of the move, in simulation or on the robot.
  Code review can't tell whether a move looks alive; a video can.
- **Commits** follow [Conventional Commits](https://www.conventionalcommits.org):
  `feat(moves): add sneezing`, `fix(moves): ...`, `docs: ...`.
- **Docstrings** say *what* the code does, in Google style. The *why*
  of a design choice goes in the commit message.

## Releases

Merging a pull request doesn't publish it. Reachy Mini Control installs the
app from its Hugging Face Space, and the Space only receives tagged
versions: a merged move reaches robots with the next release.

For maintainers, publishing a version (here 1.1.0) is:

    git switch main && git pull
    git tag -a v1.1.0 -m "Reachy Alive 1.1.0"
    git push origin v1.1.0

To roll back, run the "sync to Hugging Face" workflow from the Actions tab
on the previous tag.