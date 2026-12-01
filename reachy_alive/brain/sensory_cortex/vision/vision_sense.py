"""The vision sense: the faces the camera sees, a few times a second.

SPIKE version: scores, a low threshold, pose alignment, crops, undistortion.
"""

import logging
import time
from dataclasses import dataclass

import numpy as np
from reachy_mini import ReachyMini
from reachy_mini.media.camera_utils import undistort_points
from reachy_mini.vision.face_detector import Face, FaceDetector, _nms

from reachy_alive.brain.sensory_cortex.frames import T_HEAD_CAMERA
from reachy_alive.brain.sensory_cortex.sense import Sense
from reachy_alive.brain.sensory_cortex.vision.vision_features import (
    CameraInfo,
    Face2D,
    VisionFeatures,
)
from reachy_alive.shared_state import SharedState
from reachy_alive.spike import pose_history
from reachy_alive.spike.tuning import T

logger = logging.getLogger(__name__)

LOWEST_SCORE = 0.3  # SPIKE: find everything down to this, filter in the detector
AVERAGE_FACE_WIDTH_M = 0.195


@dataclass(frozen=True)
class ScoredFace(Face):
    """SPIKE: the SDK's Face, with its score."""

    score: float = 1.0


class ScoredFaceDetector(FaceDetector):
    """SPIKE: the SDK's YuNet, keeping each face's score."""

    def _decode(self, outputs, width):
        faces = super_decode_with_scores(self, outputs, width)
        return faces


def super_decode_with_scores(detector, outputs, width):
    """A copy of FaceDetector._decode (SDK 1.14) that keeps the score."""
    from reachy_mini.vision.face_detector import _STRIDES

    boxes, scores, faces = [], [], []
    for stride in _STRIDES:
        cls = outputs[f"cls_{stride}"][0, :, 0]
        obj = outputs[f"obj_{stride}"][0, :, 0]
        score = np.sqrt(np.clip(cls, 0.0, 1.0) * np.clip(obj, 0.0, 1.0))
        idx = np.nonzero(score >= detector._score_threshold)[0]
        if idx.size == 0:
            continue
        bbox = outputs[f"bbox_{stride}"][0][idx]
        kps = outputs[f"kps_{stride}"][0][idx]
        cols = width // stride
        col = (idx % cols).astype(np.float32)
        row = (idx // cols).astype(np.float32)
        cx = (col + bbox[:, 0]) * stride
        cy = (row + bbox[:, 1]) * stride
        w = np.exp(bbox[:, 2]) * stride
        h = np.exp(bbox[:, 3]) * stride
        for k in range(idx.size):
            box = (float(cx[k] - w[k] / 2), float(cy[k] - h[k] / 2), float(w[k]), float(h[k]))
            boxes.append(box)
            scores.append(float(score[idx[k]]))
            faces.append(
                ScoredFace(
                    bbox=box,
                    right_eye=(0.0, 0.0),
                    left_eye=(0.0, 0.0),
                    nose=(
                        float((col[k] + kps[k, 4]) * stride),
                        float((row[k] + kps[k, 5]) * stride),
                    ),
                    score=float(score[idx[k]]),
                )
            )
    return [faces[i] for i in _nms(boxes, scores, detector._nms_threshold)]


class VisionSense(Sense):
    """Looks through the camera and describes each image by its VisionFeatures."""

    NAME = "vision"
    # Wide enough to find a face up to about 2.5 m; each doubling costs about
    # twice the time to find faces.
    ANALYSED_WIDTH_PX = 320

    def __init__(
        self,
        reachy_mini: ReachyMini,
        shared_state: SharedState,
        face_finder: FaceDetector | None = None,
    ) -> None:
        """Set up the face finder."""
        super().__init__(reachy_mini, shared_state)
        self._face_finder = face_finder or ScoredFaceDetector(score_threshold=LOWEST_SCORE)
        self._costs_ms: list[float] = []

    @property
    def PERIOD_S(self) -> float:  # noqa: N802
        """SPIKE: faster while tracking on a crop."""
        tracking = self._shared_state.vision.main_face() is not None
        if T("CROP") and tracking:
            return T("TRACK_PERIOD_S")
        return T("VISION_PERIOD_S")

    def is_available(self) -> bool:
        """Return whether the robot has a camera to look through."""
        return self._reachy_mini.media.camera is not None

    def _extract_features(
        self, perceived_at: float, robot_moving_itself: bool
    ) -> VisionFeatures | None:
        """Describe the faces in the latest image, or return None if the camera isn't ready yet."""
        image = self._reachy_mini.media.get_frame()
        grabbed_at = time.monotonic()
        measured_now = self._reachy_mini.get_current_head_pose()
        measured_head_pose = measured_now
        if T("ALIGN"):
            aligned = pose_history.at(grabbed_at - T("IMAGE_AGE_S"))
            if aligned is not None:
                measured_head_pose = aligned
        camera_device = self._reachy_mini.media.camera
        camera_matrix = camera_device.K
        if image is None or camera_matrix is None:
            return None
        started = time.perf_counter()
        full_width_px = image.shape[1]
        step = max(1, full_width_px // self.ANALYSED_WIDTH_PX)
        small_image = image[::step, ::step]
        height_px, width_px = small_image.shape[:2]
        camera = CameraInfo(
            width_px=width_px,
            height_px=height_px,
            focal_px=float(camera_matrix[0, 0]) * width_px / full_width_px,
        )
        raw_faces = None
        how = "whole"
        if T("CROP"):
            raw_faces = self._faces_in_crop(image, step, camera, measured_now)
            if raw_faces is not None:
                how = "crop"
        if raw_faces is None:
            raw_faces = [
                (face, 1.0) for face in self._face_finder.detect(small_image)
            ]
        distortion = getattr(camera_device, "D", None)
        faces = [
            self._face_2d(face, scale, camera, camera_matrix, distortion, step)
            for face, scale in raw_faces
        ]
        cost_ms = (time.perf_counter() - started) * 1000
        self._log_cost(how, cost_ms)
        return VisionFeatures(
            perceived_at=perceived_at,
            camera=camera,
            measured_head_pose=measured_head_pose,
            faces=tuple(sorted(faces, key=lambda face: face.width_px, reverse=True)),
            robot_moving_itself=robot_moving_itself,
        )

    def _faces_in_crop(self, image, step, camera, head_now):
        """SPIKE D3d.8: YuNet on a crop around where the tracked face should be, or None."""
        tracked = self._shared_state.vision.main_face()
        if tracked is None:
            return None
        p = tracked.position
        T_world_camera = head_now @ T_HEAD_CAMERA
        x, y, z = (np.linalg.inv(T_world_camera) @ np.array([p.x_m, p.y_m, p.z_m, 1.0]))[:3]
        if z < 0.1:
            return None
        u = camera.focal_px * x / z + camera.width_px / 2
        v = camera.focal_px * y / z + camera.height_px / 2
        expected_width = camera.focal_px * AVERAGE_FACE_WIDTH_M / z
        side = int(min(max(2.5 * expected_width, 48), camera.height_px, camera.width_px))
        x0 = int(np.clip(u - side / 2, 0, camera.width_px - side))
        y0 = int(np.clip(v - side / 2, 0, camera.height_px - side))
        full = image[y0 * step : (y0 + side) * step, x0 * step : (x0 + side) * step]
        s2 = max(1, (side * step) // int(T("CROP_PX")))
        crop = np.ascontiguousarray(full[::s2, ::s2])
        found = self._face_finder.detect(crop)
        if not found:
            return None
        factor = s2 / step  # crop pixels to analysed pixels
        moved = []
        for face in found:
            bx, by, bw, bh = face.bbox
            moved.append(
                (
                    ScoredFace(
                        bbox=(x0 + bx * factor, y0 + by * factor, bw * factor, bh * factor),
                        right_eye=(0.0, 0.0),
                        left_eye=(0.0, 0.0),
                        nose=(x0 + face.nose[0] * factor, y0 + face.nose[1] * factor),
                        score=getattr(face, "score", 1.0),
                    ),
                    1.0,
                )
            )
        return moved

    @staticmethod
    def _face_2d(face, _scale, camera, camera_matrix, distortion, step) -> Face2D:
        left_px, top_px, width_px, height_px = face.bbox
        nose_x_px, nose_y_px = face.nose
        if T("UNDISTORT") and distortion is not None:
            x_norm, y_norm = undistort_points(
                nose_x_px * step, nose_y_px * step, camera_matrix, distortion
            )
        else:
            x_norm = (nose_x_px - camera.width_px / 2) / camera.focal_px
            y_norm = (nose_y_px - camera.height_px / 2) / camera.focal_px
        return Face2D(
            center_x_px=left_px + width_px / 2,
            center_y_px=top_px + height_px / 2,
            nose_x_px=nose_x_px,
            nose_y_px=nose_y_px,
            width_px=width_px,
            score=getattr(face, "score", 1.0),
            nose_x_norm=float(x_norm),
            nose_y_norm=float(y_norm),
        )

    @staticmethod
    def face_2d(face: Face) -> Face2D:
        """Describe a face found by the face finder (kept for the tests)."""
        left_px, top_px, width_px, height_px = face.bbox
        nose_x_px, nose_y_px = face.nose
        return Face2D(
            center_x_px=left_px + width_px / 2,
            center_y_px=top_px + height_px / 2,
            nose_x_px=nose_x_px,
            nose_y_px=nose_y_px,
            width_px=width_px,
        )

    def _log_cost(self, how: str, cost_ms: float) -> None:
        self._costs_ms.append(cost_ms)
        if len(self._costs_ms) >= 50:
            logger.info(
                "SPIKE vision cost: mean %.1f ms, max %.1f ms (last: %s)",
                sum(self._costs_ms) / len(self._costs_ms),
                max(self._costs_ms),
                how,
            )
            self._costs_ms = []
