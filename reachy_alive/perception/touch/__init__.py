"""Touch: what the robot feels through its antennas.

The sense (touch_sense.py) describes each reading by its TouchMeasurements
(touch_measurements.py): where each antenna was sent, and where it is. Every
`*_detector.py` file in this folder is a detector: it reads the measurements and
records facts in `state.touch` (state/touch_facts.py). AntennaPushDetector
(antenna_push_detector.py) spots someone pushing an antenna.
"""
