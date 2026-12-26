# Reachy Alive — notes for Claude

An open-source Reachy Mini app that makes the robot feel alive: it breathes,
plays idle moves, perceives, and will react.

**Read first:** [ARCHITECTURE.md](./ARCHITECTURE.md) for how the code is
organized, its rules, its code map, its decisions, its internals and its
roadmap;
[reachy_alive/moves/README.md](./reachy_alive/moves/README.md) for the Move
contract and how moves are written;
[reachy_alive/perception/README.md](./reachy_alive/perception/README.md)
for how senses, measurements and detectors fit, and how detectors are written;
[CONVENTIONS.md](./CONVENTIONS.md) for how to name anything.
This file only holds what those don't: the current sprint, the
environment, the hardware's limits, and the rules for a change.

## Current sprint

**D — reflexes, in progress.** Face following first: the robot looks at a
face and follows it while it holds its attention. Done: the face score
(Pollen #1600), speech renewing the attention, and a maintainer review of
the whole code (December 2026: four layers, `CONVENTIONS.md`). Released
in v1.4.0: robust tracking (coasting in `HeadAim`, crop, image/pose offset).
Next: robot tests on SDK 1.16, then the next reflexes. Sprint letters follow the order of the roadmap in
ARCHITECTURE.md: A (v1), B (senses), C (interruptible body), D (reflexes),
E (deliberation), F (arbitration).

## Decisions and internals

The decisions not to re-litigate are public: [ARCHITECTURE.md](./ARCHITECTURE.md),
section "Decisions". How a part works where its code doesn't say it lives in
the README next to that code ("Watch out for"), and in the root README's
"Good to know". Read them before proposing a change.

## Environment

- `uv`, not pip. Run `pytest` from the repo root — never the parent dir, where
  the neighbouring `reachy-conversation` project also contains a package named
  `reachy_alive`.
- Robot: Reachy Mini **Wireless**, on Wi-Fi. It boots with torque disabled;
  motion commands are then accepted but silently ignored
  (pollen-robotics/reachy_mini#1306).
- Simulator: `env -u WAYLAND_DISPLAY GDK_BACKEND=x11 reachy-mini-daemon --sim`
  (the env vars work around a MuJoCo/GLFW bug on Wayland). The simulator never
  exercises the upload path — its audio backend reads files directly. If it
  fails with `Address already in use`, another daemon is running: find it with
  `ss -ltnp | grep -E ':8000|:8443'`.
- Recorded moves are cached locally. A move added to a dataset after its first
  download is invisible until the cache is cleared:
  `rm -rf ~/.cache/huggingface/hub/datasets--<user>--<dataset>`.
- Manual visual check: `try-move yawning`, `try-move stretching`,
  `try-move recorded hiccup-full`, `try-move pollen boredom1`.
- The app's page: `http://localhost:8042` while the app runs, or
  `http://reachy-mini.local:8042` when it runs on the robot. Routes can be
  tried with `curl`, e.g. `curl -i -X POST http://localhost:8042/moves/<name>/play`.
- `pytest` passing is not enough. Asset paths, real library loading, sound
  upload and visual correctness only show up when actually running.
- Testing a branch on the robot: copy the package with rsync, from the repo
  root on the laptop, then stop Reachy Alive in Reachy Mini Control and run
  it by hand. Logs show in the terminal; Ctrl+C puts the robot to sleep.
  ```bash
  rsync -avz --delete --exclude __pycache__ reachy_alive pollen@reachy-mini.local:/home/pollen/reachy_alive_dev/
  ssh pollen@reachy-mini.local
  cd /home/pollen/reachy_alive_dev && /venvs/apps_venv/bin/python -m reachy_alive.main
  ```
  The laptop only connects out: no SSH server on it, no credentials on the
  robot, which isn't ours. The store install is untouched, so Reachy Mini
  Control keeps offering updates; never `pip install git+...@branch` on
  the robot. A branch that adds a dependency needs it installed in
  `/venvs/apps_venv` first.
- Robot logs: `ssh pollen@<ip>` (password `root`), then
  `journalctl -u reachy-mini-daemon -f`. Get the IP with
  `mini.client.get_status().wlan_ip`.
- Robot state before debugging: `mini.client.get_status().backend_status` —
  `motor_control_mode`, `nb_error`, `error`.

## Accepted hardware limits

- **Robot inert while the daemon reports healthy.** The motor controller
  retries reads but not writes, and silently drops write errors: a transient
  serial error can lose the torque-enable order. The daemon then reports
  `enabled` and `nb_error: 0`, accepts every command, and nothing moves. The
  marker is `Serial I/O recovered after N retries` in the journal. Only
  `sudo systemctl restart reachy-mini-daemon` recovers —
  `POST /api/daemon/restart` isn't enough
  (pollen-robotics/reachy-mini-motor-controller#47; see also
  pollen-robotics/reachy_mini#1306, #1417, #1430).
- **Ease into neutral before streaming.** `set_target` doesn't interpolate, so
  from the sleep pose it asks for a huge instant jump. Entry points (and
  `try-move`) ease into neutral with `goto_target` first. It reduces motor
  strain but doesn't prevent the issue above.
- **Head below z = -170 mm wedges the IK solver permanently** — commands and
  sounds keep being accepted, nothing moves, until the daemon restarts. The
  recorded moves `waiting`, `mini-deep-sleep` and `toc-toc-toc` do this
  (pollen-robotics/reachy_mini#1417).
- **Antennas jitter at exactly vertical** — neutral is `NEUTRAL_ANTENNAS_RAD`
  (~10° off), not `[0.0, 0.0]`.
- Jitter on `set_target()` — upstream bug.
- `push_audio_sample()` broken on Wireless (pollen-robotics/reachy_mini#601) —
  move audio uses `.wav` files in `assets/sounds/` via `play_sound()`.
- On Wireless, the play command is an HTTP round trip (~100-300 ms), so a
  sound may start slightly after its phase. Accepted; not observed as a
  problem so far.
- SDK and daemon versions must match. A mismatch gives no clear error — the
  robot just fails on the first recent feature used. Check with
  `uv pip show reachy-mini` and `mini.client.get_status().version`.

## SDK reference

The `reachy_mini` SDK is cloned locally at `../reachy_mini/`. Consult its
skills before writing motor or audio code — in particular
`docs/skills/motion-philosophy.md` and `docs/skills/control-loops.md`.

Key points already learned from them:
- `goto_target()` is the default (moves, choreography). It cannot react to
  anything mid-interpolation.
- `set_target()` only inside a single control loop at 50-100 Hz. Multiple
  scattered `set_target()` calls is a documented anti-pattern — `set_target()`
  lives in `RobotController` only.
- `enable_motors()` pins targets to the present pose, so call it before any
  `set_target`.
- Use `time.monotonic()`, never `time.time()`.

## Conventions

Naming, time, frames, kinds of value and code style: [CONVENTIONS.md](./CONVENTIONS.md).
What only applies to working here:

- One or two examples per creation method — never more. Two says "add another";
  five says "it's finished".
- ARCHITECTURE.md holds the only code map and the only roadmap: update them
  there, never copy them.
- Before any refactor, reread ARCHITECTURE.md, CONVENTIONS.md and this file:
  they hold the decisions not to re-litigate.

## Working on a change

- Read before proposing: ARCHITECTURE.md, CONVENTIONS.md, this file, and the
  README next to the code. When a dependency is involved (the `reachy_mini`
  SDK, the daemon), read its source.
- One kind of change per commit: move, *or* rename, *or* change behaviour.
- Run `uv run ruff check .` and `uv run pytest`, and `npm run lint` when
  `reachy_alive/static/` changed. Say what was run, and what only the robot
  can show.
- Work on a branch named `feat/…`, `fix/…`, `docs/…`, `refactor/…` or
  `chore/…`, never on `main`. Commit titles follow Conventional Commits;
  commit messages contain no apostrophes.
- PRs follow `.github/PULL_REQUEST_TEMPLATE.md`, with `Closes #N` when one
  closes an issue. Code, docs, commits, PRs and issues are in English.
- Release: a `v*` tag on `main`; CI syncs it to the Space. A fix is a patch
  version.
