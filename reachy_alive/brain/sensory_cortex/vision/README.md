# Vision

What the robot sees through its camera: for now, faces. For the steps every
detector follows, see [`../README.md`](../README.md).

## What it gives

One `VisionFeatures` 5 times a second. It describes the image, never the room:

- `faces`: every face in view, widest (nearest) first. Each `Face2D` is in
  pixels: its box's center, its nose, its box's width.
- `camera`: a `CameraInfo`, a pinhole camera. It turns a width into a
  distance, and a pixel at a distance into a point in the camera frame.
- `measured_head_pose`: `T_world_head`, measured as the image was grabbed.
- Like every sense: `perceived_at` and `robot_moving_itself`.

No image: the sense finds the faces, detectors read them. Details in
[`vision_features.py`](vision_features.py).

The detectors place what the image shows in the world frame, with
[`../frames.py`](../frames.py): `FacePresenceDetector` records a `Face3D`,
where the face's nose is in the world.

## Watch out for

- **Faces flicker.** The face finder sometimes imagines a face in a single
  image, and misses a far face for a few. Wait before deciding a face came
  or went.
- **Faces are found up to about 2 m**, less reliably at 2.5 m, and the
  distance is right to within about 20 %: faces differ.
- **Left and right are the robot's**, not yours when you face it.
- **The head isn't where we send it while it moves.** On the robot, a sway
  of ±8° every 3 s moved the head only ±4°, 0.47 s late; the image followed
  the measured pose within 55 ms. So the sense reads the measured pose as the
  image is grabbed, never the pose sent. The head's motors run a soft
  position control (P only, in Pollen's `hardware_config.yaml`).

## Detectors

| Detector | Records | How |
|---|---|---|
| `FacePresenceDetector` | a face in view, since when, and where in the world (`Face3D`); when it left | A face seen without a break for a moment appears; unseen for a while, it leaves |
