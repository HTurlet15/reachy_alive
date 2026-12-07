"""Hearing: what the robot hears through its microphones.

The sense (hearing_sense.py) describes each 20 ms frame of sound by its
HearingMeasurements (hearing_measurements.py): how loud it is. Every `*_detector.py`
file in this folder is a detector: it reads the measurements and records facts in
`state.hearing` (state/hearing_facts.py). SuddenNoiseDetector
(sudden_noise_detector.py) spots a sudden noise, like a clap or a door slamming.
"""
