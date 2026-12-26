"""The vision measurements: what the vision sense saw in one image.

The catalogue for whoever writes a vision detector: everything it can read.
"""

from dataclasses import dataclass

import numpy as np

from reachy_alive.perception.measurements import Measurements

# The average width of a face, as the SDK's FaceDetector boxes it (ears
# and hair included). A face's distance is computed from it; checked against a tape
# measure from 0.5 to 2.5 m. Faces differ by about 20 % in width, so the
# distance can be off by as much.
AVERAGE_FACE_WIDTH_M = 0.195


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
class ImageBox:
    """A rectangle in the image analysed, in its pixels: a face's box, or a region searched.

    Attributes:
        left_px: Its left edge, from the image's left.
        top_px: Its top edge, from the image's top.
        width_px: Its width.
        height_px: Its height.
    """

    left_px: float
    top_px: float
    width_px: float
    height_px: float

    @classmethod
    def whole(cls, camera: CameraInfo) -> "ImageBox":
        """Return the whole image analysed."""
        return cls(0.0, 0.0, float(camera.width_px), float(camera.height_px))

    @classmethod
    def square_around(
        cls, x_px: float, y_px: float, side_px: int, camera: CameraInfo
    ) -> "ImageBox":
        """Return a square side_px wide centred on a point, moved inside the image if needed."""
        left_px = int(np.clip(x_px - side_px / 2, 0, camera.width_px - side_px))
        top_px = int(np.clip(y_px - side_px / 2, 0, camera.height_px - side_px))
        return cls(float(left_px), float(top_px), float(side_px), float(side_px))

    def cut(self, image: np.ndarray, step: int, target_px: int) -> tuple[np.ndarray, float]:
        """Cut this box from the camera's whole image, shrunk to about target_px wide.

        Args:
            image: The camera's whole image, `step` times as wide as the image analysed.
            step: How many camera pixels make one pixel of the image analysed.
            target_px: About how wide the crop should be, in its own pixels.

        Returns:
            The crop, and how many pixels of the image analysed one crop pixel is.
        """
        crop_step = max(1, int(self.width_px * step) // target_px)
        top, left = int(self.top_px) * step, int(self.left_px) * step
        bottom = top + int(self.height_px) * step
        right = left + int(self.width_px) * step
        crop = np.ascontiguousarray(image[top:bottom:crop_step, left:right:crop_step])
        return crop, crop_step / step

    def crop_to_image(self, point_px: tuple[float, float], scale: float) -> tuple[float, float]:
        """Return a point of this box's crop, `scale` image pixels a crop pixel, in the image."""
        return self.left_px + point_px[0] * scale, self.top_px + point_px[1] * scale


@dataclass(frozen=True)
class FaceDetection:
    """A face found in one image, in pixels of the image analysed.

    Points are (x to the right, y downward), from the image's top-left
    corner. A face cut by the image's edge, or the crop's, can reach past it.

    Attributes:
        box: Its box.
        nose_image_px: Its nose.
        right_eye_image_px: Its right eye, on the left of the image.
        left_eye_image_px: Its left eye.
        score: How sure the SDK's FaceDetector is that it is a face: 0 to 1.
    """

    box: ImageBox
    nose_image_px: tuple[float, float]
    right_eye_image_px: tuple[float, float]
    left_eye_image_px: tuple[float, float]
    score: float


@dataclass(frozen=True)
class VisionMeasurements(Measurements):
    """What the camera saw in one image: what every vision detector reads.

    Attributes:
        camera: How the camera sees the image analysed.
        roi: The region of interest searched: the crop around the face in
            view, or the whole image.
        faces: Every face in view, widest first.
    """

    camera: CameraInfo
    roi: ImageBox
    faces: tuple[FaceDetection, ...]
