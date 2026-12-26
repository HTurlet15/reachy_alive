# Vision

What the robot sees through its camera: for now, faces. For the steps every
detector follows, see [`../README.md`](../README.md).

## What it gives

One `VisionMeasurements` 5 times a second, from the whole image. Once a face is
in view, from a crop around it, shrunk to about `CROP_PX`, as often as
`TRACKING_PERIOD_S` allows (about 9 a second on the robot); the whole image
only if the crop has no face. It describes the image, never the room:

- `faces`: every face in view, widest (nearest) first. Each `FaceDetection`
  is in pixels of the image: its `box` (an `ImageBox`: left, top, width,
  height), its nose and eyes (`nose_image_px`, `right_eye_image_px`,
  `left_eye_image_px`); and its `score`, how sure the SDK's `FaceDetector` is that it
  is a face (0 to 1). The sense reports every
  face down to `MIN_FACE_SCORE`, below which it is noise: detectors decide
  which ones count.
- `roi`: the region of interest searched, an `ImageBox`: the crop around the
  face in view, or the whole image. A face touching its edge may be cut.
- `camera`: a `CameraInfo`, a pinhole camera (the ROS name). It turns a
  width into a distance; `frames.image_to_camera` turns a pixel at a
  distance into a point in the camera frame.
- `perceived_at`: when the camera took the image, `IMAGE_AGE_S` before it
  arrived. A detector asks the head pose of that instant: `robot.measured_pose_at(perceived_at)`.

No image: the sense finds the faces, detectors read them. Details in
[`vision_measurements.py`](vision_measurements.py).

The detectors place what the image shows in the world frame, with
[`frames.py`](../../frames.py): `FacePresenceDetector` turns each face
found into where its nose is in the world (`nose_world_m`).

## Tracking a face

The camera is in the head, and the head moves: the same face lands
somewhere else in the image every time the head turns. So the sense stamps
each image with when it was taken, and the detector places each face with
the head pose measured at that instant (`robot.measured_pose_at(perceived_at)`),
never the pose sent: in the world frame, a still face stays still while the
head turns. From there, one image goes through the textbook tracking loop;
the sense does what one image is enough for, the tracker what needs the
past images:

```mermaid
flowchart LR
    facts[("VisionFacts<br/>the face last seen")] --> predict
    subgraph sense["VisionSense: one image"]
        predict["1 · Predict<br/>_predict<br/>where the face<br/>was last seen"] --> search
        search["2 · Search<br/>_search<br/>a crop around it,<br/>or the whole image"] --> detect
        detect["3 · Detect<br/>_detect, with the SDK's<br/>FaceDetector (YuNet)"]
    end
    detect -->|"VisionMeasurements"| score
    subgraph presence["FacePresenceDetector: across images"]
        score["keeps the faces<br/>that score enough,<br/>places each<br/>in the world"] --> associate
        subgraph tracker["FaceTracker"]
            associate["4 · Associate<br/>_associate<br/>where the face should<br/>be now, from its speed;<br/>the same face if within<br/>SAME_FACE_DEG"] --> correct
            correct["5 · Correct<br/>FaceFilter.update<br/>a FaceTrack:<br/>position, speed"]
        end
        correct --> appear["appears after<br/>APPEAR_AFTER_S,<br/>lost after<br/>DISAPPEAR_AFTER_S"]
    end
    appear --> facts
```

Two predictions, each simple enough for its job. **Search** only needs
the face last seen: between two images a face moves less than the crop,
2.5 face widths wide (on the recordings, the gap to the last position is
under 10 cm half the time, the crop about ±18 cm at 1 m). **Associate**
needs more: in a fast move, the face goes farther than `SAME_FACE_DEG`
from where it was, and only its speed brings the guess close enough
(checked on the recordings: matching against the last position instead
lost the face 13 times instead of 8).

The `FaceFilter` is an **alpha-beta filter**: it predicts where the face
should be from its speed, then corrects the position by `ALPHA` of the gap
to the face seen, and the speed by `BETA`. A face farther than `GATE_M`
from the prediction is skipped once; seen there again, the filter starts
over from it. It also starts over after a move of the robot's own, and when
the face leaves. The fact is a `FaceTrack` (one image gives a detection,
several give a track): where the face is (`position_world_m`), how fast it
moves (`velocity_world_m_s`), and `position_world_m_at(at)`.

What the robot then does with the face, from the facts to the head:
[`decision/reflexes/`](../../decision/reflexes/README.md).

## Watch out for

- **Faces flicker.** The SDK's `FaceDetector` sometimes imagines a face in a single
  image, and misses a far face for a few. Wait before deciding a face came
  or went.
- **A face's score drops** when it is half hidden or at the image's edge,
  and a face on a screen or a poster can score as high as a real one.
- **Faces are found up to about 2 m**, less reliably at 2.5 m, and the
  distance is right to within about 20 %: faces differ.
- **Left and right are the robot's**, not yours when you face it.
- **The head isn't where we send it while it moves.** On the robot, a sway
  of ±8° every 3 s moved the head only ±4°, 0.47 s late; the image followed
  the measured pose within 55 ms. So the sense reads the measured pose as the
  image is grabbed, never the pose sent. The head's motors run a soft
  position control (P only, in Pollen's `hardware_config.yaml`).

## Detectors

The SDK's `FaceDetector` finds faces in one image; our `…Detector`s turn
measurements into facts about the world, such as "a face is in view".

| Detector | Records | How |
|---|---|---|
| `FacePresenceDetector` | whether a face is in view (`is_face_in_view`), when it appeared (`last_face_appeared_at`), and where it was last seen and is tracked (`last_face_track`, a `FaceTrack` whose `perceived_at` is the last sighting); once it left, when the detector was sure (`last_face_loss_confirmed_at`) | A face seen without a break for a moment appears; unseen for a while, it leaves. It counts from `START_SCORE`, and once in view from `END_SCORE`. Once a face is in view, only the face within `SAME_FACE_DEG` of where it is tracked counts: a nearer face does not take over |
