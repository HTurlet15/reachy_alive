"""The vision measurements: what the vision sense saw in one image.

The catalogue for whoever writes a vision detector: everything it can read.
"""

from dataclasses import dataclass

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

    Points are (x to the right, y downward), from the image's top-left
    corner. A face cut by the image's edge, or the crop's, can reach past it.

    Attributes:
        box_image_px: Its box: left, top, width, height.
        nose_image_px: Its nose.
        right_eye_image_px: Its right eye, on the left of the image.
        left_eye_image_px: Its left eye.
        score: How sure the face finder is that it is a face: 0 to 1.
    """

    box_image_px: tuple[float, float, float, float]
    nose_image_px: tuple[float, float]
    right_eye_image_px: tuple[float, float]
    left_eye_image_px: tuple[float, float]
    score: float


@dataclass(frozen=True)
class VisionMeasurements(Measurements):
    """What the camera saw in one image: what every vision detector reads.

    Attributes:
        camera: How the camera sees the image analysed.
        roi_image_px: The region of interest searched: the crop around the
            face in view, or the whole image; left, top, width, height.
        faces: Every face in view, widest first.
    """

    camera: CameraInfo
    roi_image_px: tuple[float, float, float, float]
    faces: tuple[FaceDetection, ...]
