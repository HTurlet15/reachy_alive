"""The vision measurements: what the vision sense saw in one image.

The catalogue for whoever writes a vision detector: everything it can read.
"""

from dataclasses import dataclass

import numpy as np

from reachy_alive.perception.measurements import Measurements


@dataclass(frozen=True)
class CameraInfo:
    """How the camera sees the image analysed: a pinhole camera.

    Attributes:
        width_px: Width of the image analysed.
        height_px: Its height.
        focal_px: The focal length, in pixels of that image.
    """

    width_px: int
    height_px: int
    focal_px: float

    def distance_of(self, width_px: float, real_width_m: float) -> float:
        """Return how far an object real_width_m wide is, if it spans width_px."""
        return self.focal_px * real_width_m / width_px


@dataclass(frozen=True)
class FaceDetection:
    """A face found in one image, in pixels of the image analysed.

    Attributes:
        nose_image_px: Its nose: (x to the right, y downward), from the
            image's top-left corner.
        width_image_px: Width of its box.
        score: How sure the face finder is that it is a face: 0 to 1.
    """

    nose_image_px: tuple[float, float]
    width_image_px: float
    score: float


@dataclass(frozen=True)
class VisionMeasurements(Measurements):
    """What the camera saw in one image: what every vision detector reads.

    Attributes:
        camera: How the camera sees the image analysed.
        T_world_head_measured: The head pose in the world frame, measured as the image was grabbed.
        faces: Every face in view, widest first.
    """

    camera: CameraInfo
    T_world_head_measured: np.ndarray
    faces: tuple[FaceDetection, ...]
