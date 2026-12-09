"""Vision: what the robot sees through its camera.

The sense (vision_sense.py) describes each image by its VisionMeasurements
(vision_measurements.py): the faces in view, in pixels. Every `*_detector.py`
file in this folder is a detector: it reads the measurements and records facts in
`state.vision` (state/vision_facts.py). FacePresenceDetector (face_presence_detector.py)
decides when someone appears and leaves, and places them in the world (frames.py);
its FaceTracker (face_tracker.py) follows the face from image to image.
"""
