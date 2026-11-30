"""The vision features: what the vision sense saw in one image.

The catalogue for whoever writes a vision detector: everything it can read.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SeenFace:
    """A face in the camera's view.

    Attributes:
        x: Horizontal position, from -1 at the left edge of the view to 1 at
            the right edge, as the robot sees it.
        y: Vertical position, from -1 at the top edge to 1 at the bottom edge.
        distance_m: Estimated distance from the camera, in meters.
        yaw_rad: The angle of its nose from where the camera points, in
            radians: positive to the robot's left, like a LookAt.
        pitch_rad: The angle of its nose above or below where the camera
            points, in radians: positive below, like the SDK's head pitch.
    """

    x: float
    y: float
    distance_m: float
    yaw_rad: float
    pitch_rad: float


@dataclass(frozen=True)
class VisionFeatures:
    """What the camera saw in one image: what every vision detector reads.

    Attributes:
        perceived_at: When the sense perceived this, in seconds, on
            time.monotonic()'s clock: every fact a detector records from it
            is dated with it.
        faces: Every face in view, nearest first.
        robot_moving_itself: Whether a move was playing or had just ended, so
            the view itself may have been moving.
    """

    perceived_at: float
    faces: tuple[SeenFace, ...]
    robot_moving_itself: bool
