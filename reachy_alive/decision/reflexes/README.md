# Reflexes

Fast, automatic reactions to what the senses just perceived. A reflex reads
the facts it needs in the state's snapshot and may propose what to do; it
never drives the robot. For where reflexes sit among the other
decision-makers, see [`decision/`](../README.md).

## What's in here

| File | What it is |
|---|---|
| [`reflex_manager.py`](reflex_manager.py) | Asks the brief reflexes, most urgent first, whether one reacts. None yet: the first will be the grumble when an antenna is pushed |
| [`face_following.py`](face_following.py) | `FaceFollowing`: looks at a face that appears, and follows it while it holds the robot's attention |

Face following is a **continuous behaviour**, not a brief reflex: the
`ActionSelector` ticks it in its own slot, and the `ReflexManager` never
asks it. It lives here for now; where behaviours live will be settled with
the behaviour tree.

## Face following, from the image to the head

```mermaid
flowchart TD
    subgraph perception["perception/vision/ — its own thread"]
        sense["VisionSense + the SDK's FaceDetector<br/>search, detect"] --> detector["FacePresenceDetector + FaceTracker<br/>place, predict, associate, correct;<br/>appeared / lost"]
    end
    detector --> facts[("VisionFacts<br/>is_face_in_view,<br/>last_face_appeared_at,<br/>last_face_track")]
    subgraph following["FaceFollowing — the loop's thread, each tick"]
        attention["FaceAttention: when<br/>a new face starts the attention;<br/>speech renews it; it ends when the face<br/>is lost or after FACE_INTEREST_MAX_S"] --> aim
        aim["HeadAim: where<br/>LOOK_BELOW_FACE_DEG below the face;<br/>re-aim past FOLLOW_THRESHOLD_DEG;<br/>unseen for COAST_AFTER_S: coast on its speed"]
    end
    facts --> attention
    aim -->|"Proposal(LookAt)"| selector["ActionSelector<br/>chooses"]
    selector --> generator["MotionGenerator<br/>the head turns;<br/>the body follows past its dead zone"]
    generator --> controller["RobotController<br/>sends; records the pose measured"]
    controller -.->|"the head pose at each image's instant"| detector
```

How perception tracks the face (the moving camera, the tracking loop):
[`perception/vision/`](../../perception/vision/README.md#tracking-a-face).

### One face, file by file

Someone comes into view, 20° to the left. Seven stops, in the loop's order;
`frames.py` does the geometry for three of them. The same story runs as a
test: `tests/stories/test_following_a_face.py`.

1. **`perception/vision/vision_sense.py`**, 5 times a second, in the
   vision thread: the face finder (YuNet) finds the face in the image.
   Once a face is in view, in a crop around where it is tracked, about 9
   times a second, and in the whole image only if the crop has no face. The
   sense gives `VisionMeasurements`: the face as a `FaceDetection`
   (`box`, `nose_image_px`, the eyes, `score`), the region searched
   (`roi`), the camera (`CameraInfo`), all stamped with `perceived_at`:
   when the camera took the image, `IMAGE_AGE_S` before it arrived.
2. **`perception/vision/face_presence_detector.py`**: the nose goes from the
   image to the world (`frames.image_to_camera`, then `frames.camera_to_world`
   with the head pose measured when the image was taken). Its `FaceTracker`
   (`face_tracker.py`) predicts, associates and corrects: its `FaceFilter`
   smooths the face into a `FaceTrack` (`position_world_m`,
   `velocity_world_m_s`). Once a face is in view, only the face within
   `SAME_FACE_DEG` of where it is tracked counts: a phone held nearer
   doesn't take over. Seen without a break for `APPEAR_AFTER_S` (0.4 s),
   the face appears.
3. **`state/vision_facts.py`**: the detector writes a new `VisionSnapshot`:
   `is_face_in_view`, `last_face_appeared_at` and `last_face_track`, the
   `FaceTrack`.
4. **`decision/reflexes/face_following.py`**, on the next tick, in the
   loop's thread, from that tick's snapshot: `FaceAttention` sees a new
   appearance, and the attention starts. `HeadAim` aims 10° below the face
   (`frames.direction_of`), and returns a
   `LookAt(yaw_world_rad, pitch_world_rad, duration_s)`. `FaceFollowing`
   wraps it in a `Proposal`. On later ticks, it proposes again only once
   the face moved more than `FOLLOW_THRESHOLD_DEG`. If the face goes unseen
   for `COAST_AFTER_S` while still in view (it rose out of the image, say),
   `HeadAim` aims along its path, with the speed perception estimated
   (`FaceTrack.position_world_m_at`): this is coasting.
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

### Its settings

Each one says in its comment, in `face_following.py`, how it was chosen.

| Setting | Value | Chosen |
|---|---|---|
| `FACE_INTEREST_MAX_S` | 10 s | a cap, until habituation decides |
| `HOLD_AFTER_FACE_LOST_S` | 0 s | on the robot: longer stares at an empty spot |
| `LOOK_BELOW_FACE_DEG` | 10° | on the robot: 5° looks too high |
| `FOLLOW_THRESHOLD_DEG` | 2° | above a still face's jitter (0.3 to 0.4°, measured) |
| `FOLLOW_DURATION_S` | 0.3 s | on the robot: keeps up better than 0.5 s |
| `COAST_AFTER_S` / `COAST_S` / `COAST_MAX_DEG` | 0.25 s / 0.5 s / 30° | on the robot: a face rising out of the image is found again 10 to 13° away |

### Known limits

- **Standing up fast, close to the robot.** The robot may lose you, then
  find you again a moment later, instead of following you up: the tracker's
  prediction keeps rising after you stop, and your face, though in the
  image, falls outside `SAME_FACE_DEG`. Measured on recordings; a Kalman
  filter fixes it on the replay but sent the head the wrong way on the
  robot, so it waits on its branch (`feat/kalman-tracker`).
- **Up and down is the weak axis.** The body only turns left and right: it
  can't tilt to help the head look up or down.
- **One person at a time, by position only.** With several people in view,
  it stays on the one it follows while it sees them. It can't tell who is
  who: telling faces apart needs their appearance.
