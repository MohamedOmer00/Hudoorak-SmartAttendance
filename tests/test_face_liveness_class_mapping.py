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
        ([8.0, 0.0, 0.0], "spoof_class_0"),
        ([0.0, 8.0, 0.0], "live"),
        ([0.0, 0.0, 8.0], "spoof_class_2"),
    ],
)
def test_minifasnet_class_index_contract(logits, expected_class):
    detector = FaceLivenessDetector.__new__(FaceLivenessDetector)
    detector.session = FixedOutputSession(logits)
    detector.input_name = "input"
    detector.output_name = "output"
    detector.preprocess = lambda frame, bbox: np.zeros(
        (1, 3, 80, 80), dtype=np.float32
    )

    result = detector.predict(None, None)

    assert result["predicted_class"] == expected_class
    assert result["live_score"] == pytest.approx(
        result["probabilities"]["live"]
    )
    assert result["status"] == "scored_not_calibrated"


def test_minifasnet_live_class_is_output_index_one():
    assert FaceLivenessDetector.CLASS_NAMES == (
        "spoof_class_0",
        "live",
        "spoof_class_2",
    )
