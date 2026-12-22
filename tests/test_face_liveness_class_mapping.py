import numpy as np
import pytest

from backend.modules.face_liveness import FaceLivenessDetector


class FixedOutputSession:
    def __init__(self, logits):
        self.logits = np.asarray([logits], dtype=np.float32)

    def run(self, output_names, input_feed):
        return [self.logits]


@pytest.mark.parametrize(
    ("logits", "expected_class"),
    [
        ([8.0, 0.0, 0.0], "live"),
        ([0.0, 8.0, 0.0], "print_attack"),
        ([0.0, 0.0, 8.0], "replay_attack"),
    ],
)
def test_minifasnet_class_index_contract(logits, expected_class):
    detector = FaceLivenessDetector.__new__(FaceLivenessDetector)
    detector.session = FixedOutputSession(logits)
    detector.input_name = "input"
    detector.output_name = "output"
    detector.preprocess_with_diagnostics = lambda frame, bbox: (
        np.zeros((1, 3, 80, 80), dtype=np.float32),
        {
            "source_crop_size": {"width": 80, "height": 80},
            "resized_crop_size": {"width": 80, "height": 80},
            "pixel_range_bgr": {"min": [0, 0, 0], "max": [0, 0, 0]},
            "mean_bgr": [0.0, 0.0, 0.0],
            "model_input": {
                "shape": [1, 3, 80, 80],
                "dtype": "float32",
                "min": 0.0,
                "max": 0.0,
                "mean_bgr": [0.0, 0.0, 0.0],
            },
        },
    )

    result = detector.predict(None, None)

    assert result["predicted_class"] == expected_class
    assert result["live_score"] == pytest.approx(
        result["probabilities"]["live"]
    )
    assert result["status"] == "scored_not_calibrated"


def test_minifasnet_documented_class_order():
    assert FaceLivenessDetector.CLASS_NAMES == (
        "live",
        "print_attack",
        "replay_attack",
    )
