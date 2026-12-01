# Spike: tracking (D3d), never merged

Every idea of D3d behind a switch, and every setting live, in `tuning.json`.

## Run it

```bash
rsync -avz --delete --exclude __pycache__ reachy_alive pollen@reachy-mini.local:/home/pollen/reachy_alive_dev/
ssh pollen@reachy-mini.local
cd /home/pollen/reachy_alive_dev && /venvs/apps_venv/bin/python -m reachy_alive.main 2>&1 | tee spike.log
```

The first run writes `tuning.json` next to it, every switch off: the app behaves like v1.3.0.
In a second SSH window, edit it and save: it applies within a second, no restart.

```bash
ssh pollen@reachy-mini.local
cd /home/pollen/reachy_alive_dev && nano tuning.json
```

The log says `SPIKE tuning: {...}` each time a value changes, so the log shows what was on when.

## The switches

| Switch | Idea | Settings |
|---|---|---|
| `TWO_THRESHOLDS` | D3d.2: a higher score to find a face, a lower one to keep it (off: 0.6 for both) | `FIND_SCORE`, `KEEP_SCORE` |
| `SAME_FACE` | D3d.3: while one face is in view, only a face near where it should be counts | `SAME_FACE_DEG` |
| `ALIGN` | D3d.4: the head pose measured `IMAGE_AGE_S` before the image arrived, from a 3 s history | `IMAGE_AGE_S` |
| `PREDICT` | D3d.5: aim where the face will be | `LEAD_S` |
| `HYSTERESIS` | D3d.7: start re-aiming past `START_DEG`, keep going until under `STOP_DEG` (off: `FOLLOW_THRESHOLD_DEG`) | `START_DEG`, `STOP_DEG` |
| `CROP` | D3d.8: while a face is tracked, YuNet on a crop around it, every `TRACK_PERIOD_S` | `CROP_PX`, `TRACK_PERIOD_S` |
| `UNDISTORT` | D3d.9: the nose undistorted with the SDK's calibration | |

The v1.3.0 settings are live too: `ALPHA`, `BETA`, `GATE_M`, `FOLLOW_*`, `LOOK_BELOW_FACE_DEG`, `FACE_*`, `SPEECH_HOLD_S`, `APPEAR_AFTER_S`, `DISAPPEAR_AFTER_S`, `MAX_FACE_DISTANCE_M`, `VISION_PERIOD_S`.

Faces are now found down to a score of 0.3; the detector filters. D3d.6 (pitch) has no switch yet: its first step is reading the logs.

## Logs

- `DBG image`: each image: the head pose used, the threshold, the face chosen (yaw, pitch, distance) and every face seen with its score.
- `DBG re-aim`: each re-aim, how far the aim moved, and the threshold.
- `DBG tracked` (`LOG_TRACKED`): the tracker's position and speed.
- `SPIKE vision cost`: every 50 images, the time to find faces, and whether it was the whole image or a crop.

## Suggested order

One switch at a time, each for a minute: sit still, lean, walk across, crouch and stand.

1. `ALIGN` (try `IMAGE_AGE_S` 0.05, 0.1, 0.15): the root of the swing.
2. `PREDICT` with `ALIGN` on (`LEAD_S` 0.2, 0.4).
3. `HYSTERESIS`.
4. `CROP`: watch `SPIKE vision cost` and the robot's CPU (`top`).
5. `TWO_THRESHOLDS` and `SAME_FACE`: in front of a TV or a poster, with people talking.
6. `UNDISTORT`: faces at the edges of the view.
