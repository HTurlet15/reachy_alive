# Hearing

What the robot hears through its microphones. For the steps every
detector follows, see [`../README.md`](../README.md).

## What it gives

One `HearingMeasurements` every 20 ms, a frame of sound:

- `level_dbfs`: how loud the frame is, in dBFS. 0 is the loudest the
  microphones report; every -6 dB halves the sound.
- `time_listened_s`: how long the sense has listened, at the end of the
  frame: the sound's own clock.
- `voice_probability`: how much the sound sounds like a voice, from 0 to 1,
  by [Silero VAD](../../../assets/models/README.md), a small neural network.
- Like every sense: `perceived_at`, when the sense asked its sensor.

Details in [`hearing_measurements.py`](hearing_measurements.py).

## Watch out for

- **Absolute levels mean little.** The microphones adjust their gain on
  their own: it rises in a quiet room and drops when someone talks. Compare
  a level to the recent background (`Background`, in `detector.py`), not to
  a fixed number.
- **Track the sound with `time_listened_s`.** Sound arrives late or
  bunched up: `perceived_at` says when a frame was read, `time_listened_s`
  where it sits in the sound.
- **`voice_probability` changes every 32 ms, not every frame.** The model
  judges 32 ms of sound at a time: one or two frames in a row carry the
  same answer.
- **A loud sound doesn't say what it was.** A clap, the first word after a
  silence and a TV changing scene all jump 30 dB or more above the
  background.
- **Hearing never stops recording.** Over WebRTC, the SDK's
  `stop_recording()` does nothing (pollen-robotics/reachy_mini#1508), so
  `HearingSense` starts recording at its first reading and never stops. A gap
  of more than 0.5 s between readings means the page switched hearing off:
  the sound queued meanwhile is dropped, or it would read as a sudden noise.

## Detectors

| Detector | Records | How |
|---|---|---|
| `SuddenNoiseDetector` | a sudden noise | A jump above the background; a loud sound right after another is expected |
| `SpeechDetector` | whether someone speaks (`is_speaking`), and when the last speech started (`last_speech_started_at`) | Silero's recipe on `voice_probability`: speech starts at 0.5, and ends after 0.3 s under 0.35 |
