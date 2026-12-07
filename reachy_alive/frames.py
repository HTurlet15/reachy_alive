"""Frames: from where a sensor perceived something to where it is in the world.

Named like the SDK's: `world` is fixed to the robot's base, with its origin at
the neutral head (x forward, y left, z up); `head` moves with the head;
`camera` is the camera's optical frame (x right, y down, z forward).
`T_a_b` is the 4x4 transform from frame b to frame a:
`T_world_head @ T_head_camera` is `T_world_camera`.
"""

import numpy as np
from reachy_mini.vision.look_at import default_head_to_camera_transform

# Where the camera sits in the head, from the robot's CAD.
T_HEAD_CAMERA = default_head_to_camera_transform()


def camera_to_world(point_camera_m: np.ndarray, T_world_head: np.ndarray) -> np.ndarray:
    """Return a point seen in the camera frame, in the world frame.

    Args:
        point_camera_m: The point (x, y, z) in the camera frame, in meters.
        T_world_head: The head pose when the point was seen.
    """
    T_world_camera = T_world_head @ T_HEAD_CAMERA
    return (T_world_camera @ np.append(point_camera_m, 1.0))[:3]
