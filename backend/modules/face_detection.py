from pathlib import Path

import cv2


class YuNetFaceDetector:
    """Lightweight face detector based on OpenCV's YuNet FaceDetectorYN API."""

    def __init__(
        self,
        model_path=None,
        score_threshold: float = 0.7,
        nms_threshold: float = 0.3,
        top_k: int = 5000,
    ):
        project_root = Path(__file__).resolve().parents[2]
        default_model = (
            project_root
            / "models"
            / "face_detection_yunet"
            / "face_detection_yunet_2026may.onnx"
        )
        self.model_path = Path(model_path) if model_path else default_model

        if not self.model_path.is_file():
            raise FileNotFoundError(
                f"YuNet model file was not found: {self.model_path}"
            )

        face_detector_api = getattr(cv2, "FaceDetectorYN", None)
        if face_detector_api is None:
            raise RuntimeError(
                "This OpenCV build does not provide cv2.FaceDetectorYN."
            )

        self._detector = face_detector_api.create(
            str(self.model_path),
            "",
            (320, 320),
            float(score_threshold),
            float(nms_threshold),
            int(top_k),
        )
        if self._detector is None:
            raise RuntimeError("OpenCV could not create the YuNet detector.")

    def detect(self, frame):
        """Return face boxes as (x, y, width, height) tuples."""
        if frame is None or getattr(frame, "ndim", 0) < 2:
            return []

        height, width = frame.shape[:2]
        if width <= 0 or height <= 0:
            return []

        self._detector.setInputSize((int(width), int(height)))
        _, faces = self._detector.detect(frame)

        if faces is None:
            return []

        return [
            tuple(float(value) for value in face[:4])
            for face in faces
            if len(face) >= 4
        ]
