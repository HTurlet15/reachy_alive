"""Inertial: what the robot feels through its inertial unit.

The sense (inertial_sense.py) describes each reading by its InertialMeasurements
(inertial_measurements.py): the acceleration, and whether the robot was moving
itself. Every `*_detector.py` file in this folder is a detector: it reads the
measurements and records facts in `state.inertial` (state/inertial_facts.py).
BumpDetector (bump_detector.py) spots a knock on the robot or on its table.
"""
