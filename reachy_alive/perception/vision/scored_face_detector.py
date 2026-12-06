"""The SDK's face finder, keeping how sure it is of each face.

Temporary: the SDK's FaceDetector computes each face's score, then drops it.
Delete this file once the SDK's Face has a score.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from reachy_mini.vision.face_detector import _STRIDES, Face, FaceDetector, _nms


@dataclass(frozen=True)
class ScoredFace(Face):
    """A face found by YuNet, and how sure it is that it is one: 0 to 1."""

    score: float


class ScoredFaceDetector(FaceDetector):
    """The SDK's FaceDetector, whose faces keep their score."""

    def _decode(self, outputs: dict[str, NDArray[np.float32]], width: int) -> list[ScoredFace]:
        # FaceDetector._decode of SDK 1.14, building ScoredFace instead of Face.
        boxes: list[tuple[float, float, float, float]] = []
        scores: list[float] = []
        faces: list[ScoredFace] = []
        for stride in _STRIDES:
            cls = outputs[f"cls_{stride}"][0, :, 0]
            obj = outputs[f"obj_{stride}"][0, :, 0]
            score = np.sqrt(np.clip(cls, 0.0, 1.0) * np.clip(obj, 0.0, 1.0))
            idx = np.nonzero(score >= self._score_threshold)[0]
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
                box = (
                    float(cx[k] - w[k] / 2),
                    float(cy[k] - h[k] / 2),
                    float(w[k]),
                    float(h[k]),
                )
                boxes.append(box)
                scores.append(float(score[idx[k]]))
                faces.append(
                    ScoredFace(
                        bbox=box,
                        right_eye=(
                            float((col[k] + kps[k, 0]) * stride),
                            float((row[k] + kps[k, 1]) * stride),
                        ),
                        left_eye=(
                            float((col[k] + kps[k, 2]) * stride),
                            float((row[k] + kps[k, 3]) * stride),
                        ),
                        nose=(
                            float((col[k] + kps[k, 4]) * stride),
                            float((row[k] + kps[k, 5]) * stride),
                        ),
                        score=float(score[idx[k]]),
                    )
                )
        return [faces[i] for i in _nms(boxes, scores, self._nms_threshold)]
