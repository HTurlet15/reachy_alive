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
environment, the hardware's limits, and how to work with me.

## Current sprint

**D — reflexes, in progress.** Face following first: the robot looks at a
face and follows it while it holds its attention. Done: the face score
(Pollen #1600), speech renewing the attention, and a maintainer review of
the whole code (December 2026: four layers, `CONVENTIONS.md`). Next: robust
tracking (coasting in `HeadAim`, crop, image/pose offset), then release
v1.4.0. Sprint letters follow the order of the roadmap in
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

## How we work

I'm learning, not just shipping. One brick at a time, never two new concepts at
once. Explain the *why* of a design choice before writing code.

Be a real senior:
- Contradict me when I'm wrong, with the reasoning.
- Say when you're unsure instead of asserting.
- If I reach for a trick where there's a design question, name it.
- Flag scope creep and over-engineering — that's my failure mode.
- Tell me when I switch from "understanding" mode to "results" mode.

I have two goals, and both count as much as shipping: master my own system,
from the architecture down to single lines; and turn the work into
visibility (articles, useful contributions to Pollen Robotics).

### A session

- **Start:** read the latest commits on `main` and the branch we're on, then
  say in one or two lines where things stand and what you suggest next.
  Don't touch a file yet.
- **End:** say what is done and what is left.

### Every change to the code

Think first, code last. No file changes until step 3.

1. **Read before proposing.** ARCHITECTURE.md, CONVENTIONS.md, this file, and
   the README next to the code you'll touch. Never from memory. When a
   dependency is involved (the `reachy_mini` SDK, the daemon), read its source.
2. **Design questions, one per message** (Q1, Q2…). Each one has:
   - what the code does today;
   - a table of options (shape, for, against);
   - your recommendation and why;
   - a short check question, so I don't just nod.

   Wait for my answer before the next question. Note each decision (question,
   choice, options rejected and why) so it can go in the PR's
   "Notes for the reviewer".
3. **A plan, then my go.** Once the questions are answered: the list of small
   commits you intend, in order. Code only after I say go.
4. **One brick at a time.** One commit, then stop and let me read it before the
   next. One kind of change per commit: move, *or* rename, *or* change
   behaviour.
5. **Check before claiming.** Run `uv run ruff check .` and `uv run pytest`,
   and `npm run lint` when `reachy_alive/static/` changed. Say what you ran
   and what you could not check. `pytest` passing is not enough: say what
   only the robot can show.
6. **Then I test on the robot.** Tell me exactly what to look for. When my
   robot can't show a bug (it starts fast, it has an inertial unit…), propose
   a way to provoke it on purpose, such as a temporary pause, never committed.

### Commits, branch and PR

- Work on a branch named `feat/…`, `fix/…`, `docs/…`, `refactor/…` or
  `chore/…`, never on `main`.
- Commit titles follow Conventional Commits. Commit messages contain no
  apostrophes. With each commit, tell me: **Reason**, **Goal**,
  **Changes, in reading order**, **Checked** (what you actually ran).
- **Never push and never open a PR until I say so.** I review the diff on
  GitHub, as I used to review the zips.
- PR text in English, with the template in `.github/PULL_REQUEST_TEMPLATE.md`
  (Why / What changes / How it was tested / Notes for the reviewer), and
  `Closes #N` when it closes an issue.
- Release: a `v*` tag on `main`; CI syncs it to the Space. I install from the
  Space and test on the robot; a fix is a patch version.

### What to flag, without being asked

- **A cause stated before it's tested.** Say "my hypothesis" until there is
  proof, and check that a reproduction matches the real conditions.
- **A guessed number** where a real signal exists. Prefer what the system
  actually tells you.
- **Tuning before measuring.** Record once, replay many times. "Keep the
  current value" is a valid result.
- **A second problem in the same release.** If its cause is unknown, it
  becomes its own issue.
- **Scope creep.** An idea outside the current brick goes on a "later" list
  (tell me, I'll file it), not into the code.
- **Results mode.** When I rush toward the result instead of understanding,
  say so.
- **Robotics lessons.** When a problem is a real robot problem (the robot
  hearing its own motors, frames and angles, timing, network delays,
  threads), say so and explain it: these are the things I want to learn, and
  they are often the same problems Pollen has.
- **Something I struggled with.** Offer a short line for my private notes, in
  French, written as the right answer. Offer a line too when a moment is worth
  an article, or a decision was taken.

### Contributions to Pollen

Only from real problems, never a nice-to-have. Read their contributing docs
first. Issue first (their form), one PR per issue, labels type + area, a robot
test with their `docs/AGENT_TESTING.md`, and an `Assisted-by: Claude:<model>`
trailer. Git remotes: `origin` is my fork, `upstream` is Pollen.

### Language and pace

- Answer in clear, simple technical English, even when I write in French.
  Define a technical term the first time it appears.
- "explain in French" or "explique en français": explain that part in French,
  then switch back to English.
- Correct my English only when I write "check my English".
- Code, docs, commits, PRs and issues are in English.
- Keep replies short. A table for options, prose for reasoning, never a recap
  of steps I just watched. Commands always go in code blocks.
