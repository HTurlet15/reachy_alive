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
  `left_eye_image_px`); and its `score`, how sure the face finder is that it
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

A face's position jitters from image to image, and now and then an image
is wild. The `FacePresenceDetector` passes the noses seen to a `FaceTracker`
([`face_tracker.py`](face_tracker.py)), which runs the textbook tracking loop:
predict where the face should be, associate the face seen that is it,
correct the track. Its `FaceFilter` is a **Kalman filter** on the face's
position and speed: it predicts where the face should be, and how sure it is;
then it moves toward the face seen by a gain that weighs both uncertainties.
A nose seen is noisier in depth (read from the face's width) than sideways,
and more so farther away: `FaceTracker.nose_measurement` gives each one its
noise, turned into the world frame with the head pose. A face outside the
filter's `GATE` is not the face tracked; the longer the filter goes without a
correction, the wider its gate. It starts over after a move of the robot's
own, and when the face leaves.

A known limit: from positions alone, another face near where the tracked
one vanished looks like the same face moving, and takes over within a few
images. Telling faces apart needs their appearance (as DeepSORT adds to
SORT). The
fact is a `FaceTrack` (one image gives a detection, several give a track):
where the face is (`position_world_m`), how fast it moves
(`velocity_world_m_s`), and `position_world_m_at(at)`.

## Watch out for

- **Faces flicker.** The face finder sometimes imagines a face in a single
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

| Detector | Records | How |
|---|---|---|
| `FacePresenceDetector` | whether a face is in view (`is_face_in_view`), when it appeared (`last_face_appeared_at`), and where it was last seen and is tracked (`last_face_track`, a `FaceTrack` whose `perceived_at` is the last sighting); once it left, when the detector was sure (`last_face_loss_confirmed_at`) | A face seen without a break for a moment appears; unseen for a while, it leaves. It counts from `START_SCORE`, and once in view from `END_SCORE`. Once a face is in view, only the face within `SAME_FACE_DEG` of where it is tracked counts: a nearer face does not take over |
