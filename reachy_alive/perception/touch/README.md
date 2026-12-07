# Touch

What the robot feels through its antennas: where they are, against where
they were sent. For the steps every detector follows, see
[`../README.md`](../README.md).

## What it gives

One `TouchMeasurements` 50 times a second, each value for both antennas, in
`ANTENNA_SIDES` order (right, then left):

- `measured_rad`: where each antenna is, in radians. `None` for an antenna
  the page switched off (they are switched off one by one, such as a faulty
  one): it isn't read.
- Like every sense: `perceived_at`, when the sense asked its sensor.

Where the antennas were sent isn't measured: a detector reads it from the
robot's state, `robot.last_commanded_pose()`, with when it was sent (`.at`).

Details in [`touch_measurements.py`](touch_measurements.py).

## Watch out for

- **The antennas never stop.** They sway with the breathing, and the motor
  runs behind the position commanded: about 80 ms on the left, 110 ms on the right.
  Compare the measure to the positions commanded a moment ago, not to the latest
  one.
- **Antennas differ from robot to robot.** Some sway in jerks, as far as a
  push. The page can switch one off: forget an antenna while its
  `measured_rad` is `None`.
- **Simulation swaps the order**: the left antenna comes first there.

## Detectors

| Detector | Records | How |
|---|---|---|
| `AntennaPushDetector` | whether an antenna is pushed (`is_antenna_pushed`), and when the last push started (`last_antenna_push_started_at`) | The measure stands outside where the motor's lag allows it to be |
