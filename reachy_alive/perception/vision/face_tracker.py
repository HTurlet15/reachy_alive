"""The face tracker: one face followed from image to image, as in a textbook tracking loop."""

from dataclasses import dataclass

import numpy as np

from reachy_alive.frames import T_HEAD_CAMERA, camera_to_world, image_to_camera
from reachy_alive.perception.vision.vision_measurements import (
    AVERAGE_FACE_WIDTH_M,
    FaceDetection,
    VisionMeasurements,
)
from reachy_alive.state.vision_facts import FaceTrack


@dataclass(frozen=True)
class NoseMeasurement:
    """Where a face's nose was seen in one image, and how noisy that is.

    Attributes:
        position_world_m: Where the nose is, in the world frame, in meters.
        noise_world_m2: How noisy that position is: its covariance in the
            world frame, in square meters (the textbook's R).
    """

    position_world_m: np.ndarray
    noise_world_m2: np.ndarray


@dataclass(frozen=True)
class Prediction:
    """Where the face tracked should be at a given time, and how sure that is.

    Attributes:
        state: Position (x, y, z) then speed, in the world frame (the textbook's x).
        covariance: How unsure the state is, 6 by 6 (the textbook's P).
    """

    state: np.ndarray
    covariance: np.ndarray

    @property
    def position_world_m(self) -> np.ndarray:
        """Return where the face should be."""
        return self.state[:3]


class FaceTracker:
    """Tracks one face from image to image: predict, associate, correct.

    The textbook tracking loop, for each image:
    Step 1 - Predict: where the face tracked should be when the image was taken.
    Step 2 - Search: where in the image to look (VisionSense).
    Step 3 - Detect: the faces in that region (VisionSense, with the FaceFinder).
    Step 4 - Associate: which face seen is the one tracked.
    Step 5 - Correct: the track moved toward that face, by its FaceFilter.

    Until the face is confirmed (in view), it takes the nearest face; then
    only a face inside the filter's gate: another face is not it.
    """

    # Farther faces are ignored. Measured on the robot: beyond 2 m, the distance
    # read from the face's width is no longer reliable.
    MAX_FACE_DISTANCE_M = 2.0
    # How noisy a nose seen in the image is, in the camera frame. Measured on the
    # recording still-1m (8 Dec. 2026, Hugo still at 0.9 m): 0.5 cm sideways and
    # 2.4 cm in depth, from one image to the next. Sideways, a pixel covers more
    # with distance; in depth, the face's width shrinks with it: so the noise
    # grows with the distance, and with its square.
    SIDE_NOISE_M_PER_M = 0.005
    DEPTH_NOISE_M_PER_M2 = 0.03

    def __init__(self) -> None:
        """Start with no face tracked."""
        self._filter = FaceFilter()

    def forget(self) -> None:
        """Forget the face tracked: the next one starts over."""
        self._filter.forget()

    def track(
        self,
        faces: list[FaceDetection],
        measurements: VisionMeasurements,
        T_world_head: np.ndarray,  # noqa: N803
        is_confirmed: bool,
    ) -> FaceTrack | None:
        """Track the face through one image; return its track, or None if it isn't seen.

        Args:
            faces: The faces found in the image, nearest first.
            measurements: What the image gave: when it was taken, and the camera.
            T_world_head: The head pose measured when the image was taken.
            is_confirmed: Whether the face tracked is in view: only then must
                a face be the same one to be taken.
        """
        # Step 1 - Predict
        prediction = self._filter.predict(measurements.perceived_at)

        # Step 4 - Associate
        noses = [self.nose_measurement(face, measurements, T_world_head) for face in faces]
        noses = [
            nose
            for nose in noses
            if np.linalg.norm(nose.position_world_m) <= self.MAX_FACE_DISTANCE_M
        ]
        nose = self._associate(noses, prediction, is_confirmed)
        if nose is None:
            return None

        # Step 5 - Correct
        return self._filter.update(nose, prediction, measurements.perceived_at)

    @classmethod
    def nose_measurement(
        cls,
        face: FaceDetection,
        measurements: VisionMeasurements,
        T_world_head: np.ndarray,  # noqa: N803
    ) -> NoseMeasurement:
        """Return where the nose of a face found in the image is, in the world frame, and how noisy.

        The textbook's measurement model: the noise is a cigar along the camera's
        line of sight, turned into the world frame with the head pose.
        """
        camera = measurements.camera
        distance_m = camera.distance_of(face.box.width_px, AVERAGE_FACE_WIDTH_M)
        nose_x_px, nose_y_px = face.nose_image_px
        nose_camera_m = image_to_camera(
            nose_x_px, nose_y_px, distance_m, camera.width_px, camera.height_px, camera.focal_px
        )
        side_noise_m = cls.SIDE_NOISE_M_PER_M * distance_m
        depth_noise_m = cls.DEPTH_NOISE_M_PER_M2 * distance_m**2
        # The camera looks along its z axis.
        noise_camera_m2 = np.diag([side_noise_m**2, side_noise_m**2, depth_noise_m**2])
        world_from_camera = (T_world_head @ T_HEAD_CAMERA)[:3, :3]
        return NoseMeasurement(
            position_world_m=camera_to_world(nose_camera_m, T_world_head),
            noise_world_m2=world_from_camera @ noise_camera_m2 @ world_from_camera.T,
        )

    def _associate(
        self, noses: list[NoseMeasurement], prediction: Prediction | None, is_confirmed: bool
    ) -> NoseMeasurement | None:
        """Return the nose seen that is the face tracked, or None."""
        if not noses:
            return None
        if not is_confirmed or prediction is None:
            return noses[0]
        gaps = [self._filter.gap(nose, prediction) for nose in noses]
        nearest = int(np.argmin(gaps))
        return noses[nearest] if gaps[nearest] <= FaceFilter.GATE else None


class FaceFilter:
    """A Kalman filter on the face's position and speed, in the world frame.

    The textbook constant-velocity model: the face keeps its speed, give or
    take random accelerations. Each image, it predicts the face and how sure
    it is (Predict), then moves toward the face seen by a gain that weighs
    both uncertainties (Correct). The longer without a correction, the less
    sure it is: the more it trusts the next face seen, and the wider its gate.
    """

    # How hard a face can change speed: the textbook's q, in m^2/s^3. Chosen on
    # the replay of the recordings of 8 Dec. 2026: the value where the filter is
    # consistent for a person moving (the gap averages 3 typical errors squared,
    # as it should). A still face would want 0.1: at rest the track jitters
    # 1.4 cm at 1 m, under the head's 2 degree re-aim threshold.
    ACCELERATION_NOISE_M2_S3 = 1.0
    # How fast a new face may be moving, before its speed is known. A cap, not a measure.
    START_SPEED_M_S = 1.0
    # A face seen farther than this from the prediction, in typical errors
    # squared (Mahalanobis), is not the face tracked: 99 % of real faces fall
    # inside (chi-square, 3 degrees of freedom).
    GATE = 11.34

    def __init__(self) -> None:
        """Start with no face."""
        self.forget()

    def forget(self) -> None:
        """Forget the face tracked: the next one starts over."""
        self._track: FaceTrack | None = None
        self._covariance: np.ndarray | None = None

    def predict(self, at: float) -> Prediction | None:
        """Return where the face tracked should be at `at`, and how sure; None if none is."""
        if self._track is None:
            return None
        dt_s = at - self._track.perceived_at
        # The textbook's F: the position moves on by the speed.
        transition = np.eye(6)
        transition[:3, 3:] = dt_s * np.eye(3)
        # The textbook's Q: random accelerations, over dt_s.
        process_noise = self.ACCELERATION_NOISE_M2_S3 * np.block(
            [
                [dt_s**3 / 3 * np.eye(3), dt_s**2 / 2 * np.eye(3)],
                [dt_s**2 / 2 * np.eye(3), dt_s * np.eye(3)],
            ]
        )
        state = np.concatenate([self._track.position_world_m, self._track.velocity_world_m_s])
        return Prediction(
            state=transition @ state,
            covariance=transition @ self._covariance @ transition.T + process_noise,
        )

    @staticmethod
    def gap(nose: NoseMeasurement, prediction: Prediction) -> float:
        """Return how far the nose seen is from the prediction, in typical errors squared."""
        residual_m = nose.position_world_m - prediction.position_world_m
        return float(residual_m @ np.linalg.solve(FaceFilter._spread(nose, prediction), residual_m))

    def update(
        self, nose: NoseMeasurement, prediction: Prediction | None, perceived_at: float
    ) -> FaceTrack:
        """Take in the face seen in the image taken at perceived_at, and return its track.

        Args:
            nose: The face seen.
            prediction: What predict gave for perceived_at; None if no face is tracked.
            perceived_at: When the image was taken (time.monotonic()).
        """
        if prediction is None or self.gap(nose, prediction) > self.GATE:
            return self._start(nose, perceived_at)
        residual_m = nose.position_world_m - prediction.position_world_m
        # The textbook's K: how far to move the position and the speed, per meter of gap.
        gain = prediction.covariance[:, :3] @ np.linalg.inv(self._spread(nose, prediction))
        state = prediction.state + gain @ residual_m
        self._covariance = prediction.covariance - gain @ prediction.covariance[:3, :]
        return self._record(state, perceived_at)

    @staticmethod
    def _spread(nose: NoseMeasurement, prediction: Prediction) -> np.ndarray:
        """Return how far apart the nose seen and the prediction may be: the textbook's S."""
        return prediction.covariance[:3, :3] + nose.noise_world_m2

    def _start(self, nose: NoseMeasurement, perceived_at: float) -> FaceTrack:
        """Start tracking from the face seen: its speed unknown."""
        self._covariance = np.block(
            [
                [nose.noise_world_m2, np.zeros((3, 3))],
                [np.zeros((3, 3)), self.START_SPEED_M_S**2 * np.eye(3)],
            ]
        )
        return self._record(np.concatenate([nose.position_world_m, np.zeros(3)]), perceived_at)

    def _record(self, state: np.ndarray, perceived_at: float) -> FaceTrack:
        """Keep the state as the face's track, and return it."""
        self._track = FaceTrack(
            perceived_at=perceived_at,
            position_world_m=tuple(float(m) for m in state[:3]),
            velocity_world_m_s=tuple(float(m_s) for m_s in state[3:]),
        )
        return self._track
