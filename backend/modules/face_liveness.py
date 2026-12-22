"""
Hudoorak - Face Liveness Detection
MiniFASNetV2 ONNX baseline.

Important:
- This module scores one detected face per frame.
- It does not make a calibrated accept/reject decision.
- It does not save images or record attendance.
"""

from pathlib import Path
from typing import Sequence

import cv2
import numpy as np
import onnxruntime as ort


class FaceLivenessDetector:
    """Run MiniFASNetV2 face anti-spoofing inference."""

    MODEL_NAME = "MiniFASNetV2"
    CROP_SCALE = 2.7
    INPUT_WIDTH = 80
    INPUT_HEIGHT = 80

    # Upstream MiniVision inference contract: class index 1 is REAL.
    # The upstream test.py maps only index 1 to RealFace; indices 0 and 2
    # are both fake. Their individual attack subtype is not established
    # by that inference contract, so keep them deliberately unnamed.
    CLASS_NAMES = (
        "spoof_class_0",
        "live",
        "spoof_class_2",
    )
    LIVE_CLASS_INDEX = 1

    def __init__(self, model_path=None):
        if model_path is None:
            project_root = Path(__file__).resolve().parents[2]
            model_path = (
                project_root
                / "models"
                / "face_liveness"
                / "minifasnet_v2.onnx"
            )

        self.model_path = Path(model_path)

        if not self.model_path.is_file():
            raise FileNotFoundError(
                f"Liveness model not found: {self.model_path}"
            )

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1

        self.session = ort.InferenceSession(
            str(self.model_path),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )

        inputs = self.session.get_inputs()
        outputs = self.session.get_outputs()

        if len(inputs) != 1:
            raise RuntimeError(
                f"Expected one model input, found {len(inputs)}"
            )

        if len(outputs) != 1:
            raise RuntimeError(
                f"Expected one model output, found {len(outputs)}"
            )

        input_meta = inputs[0]
        output_meta = outputs[0]

        if input_meta.type != "tensor(float)":
            raise RuntimeError(
                f"Unsupported model input type: {input_meta.type}"
            )

        if input_meta.shape[1:] != [3, 80, 80]:
            raise RuntimeError(
                f"Unexpected model input shape: {input_meta.shape}"
            )

        if output_meta.shape[1:] != [3]:
            raise RuntimeError(
                f"Unexpected model output shape: {output_meta.shape}"
            )

        self.input_name = input_meta.name
        self.output_name = output_meta.name

    @staticmethod
    def _validate_frame(frame):
        if not isinstance(frame, np.ndarray):
            raise ValueError("Frame must be a NumPy array")

        if frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("Frame must have three BGR channels")

        if frame.dtype != np.uint8:
            raise ValueError("Frame must use uint8 pixel values")

        if frame.shape[0] < 2 or frame.shape[1] < 2:
            raise ValueError("Frame dimensions are too small")

    @staticmethod
    def _validate_bbox(bbox_xywh):
        if not isinstance(bbox_xywh, Sequence):
            raise ValueError("Bounding box must be a sequence")

        if len(bbox_xywh) != 4:
            raise ValueError(
                "Bounding box must contain x, y, width, height"
            )

        values = np.asarray(bbox_xywh, dtype=np.float64)

        if not np.all(np.isfinite(values)):
            raise ValueError("Bounding box contains invalid values")

        x, y, width, height = values.tolist()

        if width <= 0 or height <= 0:
            raise ValueError("Bounding box dimensions must be positive")

        return x, y, width, height

    def _crop_face_with_metadata(self, frame, bbox_xywh):
        """
        Expand the face box by 2.7x and return a resized crop plus
        non-image preprocessing diagnostics.
        """

        self._validate_frame(frame)

        x, y, box_w, box_h = self._validate_bbox(bbox_xywh)

        src_h, src_w = frame.shape[:2]

        # Reject bounding boxes that do not intersect the frame.
        if (
            x + box_w <= 0
            or y + box_h <= 0
            or x >= src_w
            or y >= src_h
        ):
            raise ValueError(
                "Face bounding box does not intersect the frame"
            )

        scale = min(
            (src_h - 1) / box_h,
            (src_w - 1) / box_w,
            self.CROP_SCALE,
        )

        new_w = box_w * scale
        new_h = box_h * scale

        center_x = x + box_w / 2
        center_y = y + box_h / 2

        left = center_x - new_w / 2
        top = center_y - new_h / 2
        right = center_x + new_w / 2
        bottom = center_y + new_h / 2

        # Match the reference implementation: clip each crop edge to
        # the frame boundary without shifting the opposite edge.
        left = max(0, int(left))
        top = max(0, int(top))
        right = min(src_w - 1, int(right))
        bottom = min(src_h - 1, int(bottom))

        if right <= left or bottom <= top:
            raise ValueError("Face crop is empty or invalid")

        crop = frame[top:bottom + 1, left:right + 1]

        if crop.size == 0:
            raise ValueError("Face crop contains no pixels")

        source_crop_height, source_crop_width = crop.shape[:2]
        resized_face = cv2.resize(
            crop,
            (self.INPUT_WIDTH, self.INPUT_HEIGHT),
            interpolation=cv2.INTER_LINEAR,
        )

        # Diagnostics contain aggregate pixel statistics only. No crop or
        # biometric image data is retained or returned.
        diagnostics = {
            "source_crop_bbox_xyxy": [
                int(left), int(top), int(right), int(bottom)
            ],
            "source_crop_size": {
                "width": int(source_crop_width),
                "height": int(source_crop_height),
            },
            "resized_crop_size": {
                "width": int(self.INPUT_WIDTH),
                "height": int(self.INPUT_HEIGHT),
            },
            "pixel_range_bgr": {
                "min": [
                    int(value) for value in resized_face.min(axis=(0, 1))
                ],
                "max": [
                    int(value) for value in resized_face.max(axis=(0, 1))
                ],
            },
            "mean_bgr": [
                float(value)
                for value in resized_face.mean(axis=(0, 1), dtype=np.float64)
            ],
        }
        return resized_face, diagnostics

    def _crop_face(self, frame, bbox_xywh):
        """Return only the resized BGR crop (compatibility helper)."""
        face, _ = self._crop_face_with_metadata(frame, bbox_xywh)
        return face

    def preprocess_with_diagnostics(self, frame, bbox_xywh):
        """Build model input and return aggregate, non-image diagnostics."""

        face, diagnostics = self._crop_face_with_metadata(frame, bbox_xywh)

        # Match MiniVision's upstream inference preprocessing exactly.
        # In src/data_io/functional.py, to_tensor() converts the BGR ndarray
        # to CHW and returns img.float(); the /255 division is explicitly
        # commented out there. Keep the trained model's original 0..255 scale.
        face = face.astype(np.float32)
        face = np.transpose(face, (2, 0, 1))
        face = np.expand_dims(face, axis=0)
        model_input = np.ascontiguousarray(face, dtype=np.float32)

        diagnostics["model_input"] = {
            "shape": [int(value) for value in model_input.shape],
            "dtype": str(model_input.dtype),
            "min": float(model_input.min()),
            "max": float(model_input.max()),
            "mean_bgr": [
                float(value)
                for value in model_input.mean(axis=(0, 2, 3), dtype=np.float64)
            ],
        }
        return model_input, diagnostics

    def preprocess(self, frame, bbox_xywh):
        """Convert a BGR 0..255 face crop to float32 NCHW input."""
        model_input, _ = self.preprocess_with_diagnostics(frame, bbox_xywh)
        return model_input

    @staticmethod
    def _softmax(logits):
        logits = np.asarray(logits, dtype=np.float64)

        shifted = logits - np.max(
            logits,
            axis=1,
            keepdims=True,
        )

        exp_values = np.exp(shifted)

        return exp_values / np.sum(
            exp_values,
            axis=1,
            keepdims=True,
        )

    def predict(self, frame, bbox_xywh):
        """
        Return per-frame class probabilities.

        This is a raw model assessment, not a final
        biometric authorization decision.
        """

        model_input, preprocessing_diagnostics = (
            self.preprocess_with_diagnostics(frame, bbox_xywh)
        )

        raw_output = self.session.run(
            [self.output_name],
            {self.input_name: model_input},
        )[0]

        logits = np.asarray(raw_output, dtype=np.float64)

        if logits.shape != (1, 3):
            raise RuntimeError(
                f"Unexpected inference output shape: {logits.shape}"
            )

        if not np.all(np.isfinite(logits)):
            raise RuntimeError("Model returned non-finite values")

        probabilities = self._softmax(logits)

        if not np.all(np.isfinite(probabilities)):
            raise RuntimeError("Softmax returned invalid probabilities")

        probs = probabilities[0]

        predicted_index = int(np.argmax(probs))

        probability_map = {
            name: float(probs[index])
            for index, name in enumerate(self.CLASS_NAMES)
        }

        return {
            "status": "scored_not_calibrated",
            "model": self.MODEL_NAME,
            "predicted_class": self.CLASS_NAMES[predicted_index],
            "confidence": float(probs[predicted_index]),
            "live_score": float(probs[self.LIVE_CLASS_INDEX]),
            "probabilities": probability_map,
            "preprocessing": preprocessing_diagnostics,
        }

