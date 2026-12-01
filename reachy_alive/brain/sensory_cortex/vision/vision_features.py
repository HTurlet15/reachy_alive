"""The vision features: what the vision sense saw in one image.

The catalogue for whoever writes a vision detector: everything it can read.
"""

from dataclasses import dataclass

import numpy as np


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

    def point_at(self, x_px: float, y_px: float, distance_m: float) -> np.ndarray:
        """Return the point at a pixel, distance_m away, in the camera frame (frames.py)."""
        return np.array([
            (x_px - self.width_px / 2) * distance_m / self.focal_px,
            (y_px - self.height_px / 2) * distance_m / self.focal_px,
            distance_m,
        ])


@dataclass(frozen=True)
class Face2D:
    """A face in the image analysed, in pixels from its top-left corner.

    Attributes:
        center_x_px: Center of its box, growing to the right.
        center_y_px: Center of its box, growing downward.
        nose_x_px: Its nose.
        nose_y_px: Its nose.
        width_px: Width of its box.
    """

    center_x_px: float
    center_y_px: float
    nose_x_px: float
    nose_y_px: float
    width_px: float
    score: float = 1.0  # SPIKE
    # SPIKE: the nose on the camera's z = 1 plane (undistorted when UNDISTORT is on)
    nose_x_norm: float | None = None
    nose_y_norm: float | None = None


@dataclass(frozen=True)
class VisionFeatures:
    """What the camera saw in one image: what every vision detector reads.

    Attributes:
        perceived_at: When the sense perceived this, in seconds, on
            time.monotonic()'s clock: every fact a detector records from it
            is dated with it.
        camera: How the camera sees the image analysed.
        measured_head_pose: T_world_head, measured as the image was grabbed.
        faces: Every face in view, widest first.
        robot_moving_itself: Whether a move was playing or had just ended, so
            the view itself may have been moving.
    """

    perceived_at: float
    camera: CameraInfo
    measured_head_pose: np.ndarray
    faces: tuple[Face2D, ...]
    robot_moving_itself: bool
