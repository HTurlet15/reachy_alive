# Decision

What the robot does next. Decision-makers read the facts and **propose**;
one component, the `ActionSelector`, **chooses** one proposal per tick. No
decision-maker drives the robot: what is chosen goes to
[`control/`](../control/README.md). The big picture: [ARCHITECTURE.md](../../ARCHITECTURE.md#1--propose),
sections "1 · Propose" and "2 · Choose".

## What's in here

| File or folder | What it is |
|---|---|
| [`proposal.py`](proposal.py) | What a decision-maker hands on: a `Proposal` (a move to start, where to look, or both), for one tick; and the `TickResult` a continuous behaviour returns each tick |
| [`reflexes/`](reflexes/README.md) | The reactions to what the senses perceive, and face following |
| [`idle_manager.py`](idle_manager.py) | Proposes an idle move, such as a yawn, once the robot has been idle for a while |
| [`action_selector.py`](action_selector.py) | Chooses, each tick, which proposal the robot follows |

## One tick

```mermaid
flowchart LR
    snapshot[("the state's snapshot<br/>for this tick")] --> reflexes["ReflexManager<br/>brief reflexes"]
    snapshot --> following["FaceFollowing<br/>continuous"]
    snapshot --> idle["IdleManager"]
    page(["the app's page"]) --> selector
    reflexes --> selector["ActionSelector<br/>chooses one"]
    following --> selector
    idle --> selector
    selector --> generator["control/<br/>MotionGenerator"]
```

The order, when several propose: a reflex, then a move requested from the
page, then face following, then an idle move. A move plays to its end
before anything else is chosen. The `ActionSelector`'s docstring holds the
full rules, next to the code that applies them.

Two kinds of decision-makers:

- **Brief** ones react once, then end: a reflex, a move from the page, an
  idle move. They answer `propose(snapshot, now)`.
- **Continuous** ones last as long as their cause: face following. They are
  **ticked**: each tick, `tick(snapshot, now)` returns a `TickResult`, an
  order only when what they want changes, and whether they are running.
  While one runs, no idle move plays.
