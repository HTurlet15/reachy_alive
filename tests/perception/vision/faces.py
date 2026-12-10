"""Faces for the vision tests: found in a 320x180 image, as the sense gives them."""

import numpy as np

from reachy_alive.perception.vision.vision_measurements import (
    AVERAGE_FACE_WIDTH_M,
    CameraInfo,
    FaceDetection,
    ImageBox,
    VisionMeasurements,
)

CAMERA = CameraInfo(width_px=320, height_px=180, focal_px=140.0)
STRAIGHT_AHEAD = np.eye(4)


def face_at(distance_m: float, nose_x_px: float = 160.0, nose_y_px: float = 90.0) -> FaceDetection:
    """A face distance_m away, its nose at these pixels (the image's center by default)."""
    width_px = CAMERA.focal_px * AVERAGE_FACE_WIDTH_M / distance_m
    return FaceDetection(
        box=ImageBox(nose_x_px - width_px / 2, nose_y_px - width_px / 2, width_px, width_px),
        nose_image_px=(nose_x_px, nose_y_px),
        right_eye_image_px=(nose_x_px - width_px / 4, nose_y_px - width_px / 6),
        left_eye_image_px=(nose_x_px + width_px / 4, nose_y_px - width_px / 6),
        score=0.9,
    )


def seen(t, *faces) -> VisionMeasurements:
    """The measurements of one image taken at t."""
    return VisionMeasurements(
        perceived_at=t, camera=CAMERA, roi=ImageBox.whole(CAMERA), faces=faces
    )
