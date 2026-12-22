import cv2
import numpy as np
import pytest

from backend.modules.face_liveness import FaceLivenessDetector


def make_detector():
    """Create the detector without loading the ONNX model."""
    return FaceLivenessDetector.__new__(FaceLivenessDetector)


def reference_crop(frame, bbox_xywh):
    """Reproduce the reference crop geometry for comparison."""
    x, y, box_w, box_h = map(float, bbox_xywh)
    src_h, src_w = frame.shape[:2]

    scale = min(
        (src_h - 1) / box_h,
        (src_w - 1) / box_w,
        2.7,
    )

    new_w = box_w * scale
    new_h = box_h * scale

    center_x = x + box_w / 2
    center_y = y + box_h / 2

    x1 = max(0, int(center_x - new_w / 2))
    y1 = max(0, int(center_y - new_h / 2))
    x2 = min(src_w - 1, int(center_x + new_w / 2))
    y2 = min(src_h - 1, int(center_y + new_h / 2))

    if x2 < x1 or y2 < y1:
        raise ValueError("Bounding box does not overlap the frame")

    crop = frame[y1:y2 + 1, x1:x2 + 1]

    if crop.size == 0:
        raise ValueError("Reference crop is empty")

    return cv2.resize(
        crop,
        (80, 80),
        interpolation=cv2.INTER_LINEAR,
    )


@pytest.fixture
def detector():
    return make_detector()


@pytest.fixture
def frame():
    return np.full((240, 320, 3), 100, dtype=np.uint8)


def test_center_crop_matches_reference(detector, frame):
    bbox = (120, 80, 40, 40)

    actual = detector._crop_face(frame, bbox)
    expected = reference_crop(frame, bbox)

    assert actual.shape == (80, 80, 3)
    assert np.array_equal(actual, expected)


@pytest.mark.parametrize(
    "bbox",
    [
        (0, 70, 80, 90),
        (250, 70, 80, 90),
        (110, 0, 80, 90),
        (110, 170, 80, 90),
    ],
    ids=["left-edge", "right-edge", "top-edge", "bottom-edge"],
)
def test_edge_crops_match_reference(detector, frame, bbox):
    actual = detector._crop_face(frame, bbox)
    expected = reference_crop(frame, bbox)

    assert actual.shape == (80, 80, 3)
    assert np.array_equal(actual, expected)


@pytest.mark.parametrize(
    "bbox",
    [
        (-15, 70, 80, 90),
        (250, 70, 100, 90),
        (110, -20, 80, 90),
        (110, 170, 80, 100),
    ],
    ids=[
        "partial-left",
        "partial-right",
        "partial-top",
        "partial-bottom",
    ],
)
def test_partially_outside_boxes_match_reference(detector, frame, bbox):
    actual = detector._crop_face(frame, bbox)
    expected = reference_crop(frame, bbox)

    assert actual.shape == (80, 80, 3)
    assert np.array_equal(actual, expected)


@pytest.mark.parametrize(
    "bbox",
    [
        (-200, 70, 50, 50),
        (400, 70, 50, 50),
        (100, -200, 50, 50),
        (100, 300, 50, 50),
    ],
)
def test_box_outside_frame_is_rejected(detector, frame, bbox):
    with pytest.raises(ValueError):
        detector._crop_face(frame, bbox)


@pytest.mark.parametrize(
    "bbox",
    [
        (100, 80, 1, 1),
        (50, 40, 250, 180),
    ],
    ids=["small-box", "large-box"],
)
def test_small_and_large_boxes_return_valid_crop(detector, frame, bbox):
    result = detector._crop_face(frame, bbox)

    assert result.shape == (80, 80, 3)
    assert result.dtype == np.uint8


@pytest.mark.parametrize(
    "bbox",
    [
        (10, 10, 0, 20),
        (10, 10, 20, 0),
        (10, 10, -5, 20),
        (float("nan"), 10, 20, 20),
        (10, float("inf"), 20, 20),
        (10, 10, 20),
    ],
)
def test_invalid_bounding_boxes_are_rejected(detector, frame, bbox):
    with pytest.raises(ValueError):
        detector._crop_face(frame, bbox)


def test_preprocess_preserves_bgr_channel_order_and_upstream_scale(detector):
    frame = np.empty((120, 120, 3), dtype=np.uint8)
    frame[:, :, 0] = 10
    frame[:, :, 1] = 80
    frame[:, :, 2] = 200

    tensor = detector.preprocess(frame, (30, 30, 60, 60))

    assert tensor.shape == (1, 3, 80, 80)
    assert tensor.dtype == np.float32

    # MiniVision's upstream ToTensor keeps raw float pixel values (0..255).
    assert np.allclose(tensor[0, 0], 10.0)
    assert np.allclose(tensor[0, 1], 80.0)
    assert np.allclose(tensor[0, 2], 200.0)


def test_preprocess_preserves_upstream_0_255_input_range(detector, frame):
    tensor = detector.preprocess(frame, (80, 60, 80, 90))

    assert tensor.shape == (1, 3, 80, 80)
    assert tensor.dtype == np.float32
    assert np.isfinite(tensor).all()
    assert tensor.min() == pytest.approx(100.0)
    assert tensor.max() == pytest.approx(100.0)
    assert np.allclose(tensor, 100.0)

def test_preprocess_diagnostics_report_aggregate_values_only(detector, frame):
    tensor, diagnostics = detector.preprocess_with_diagnostics(
        frame, (80, 60, 80, 90)
    )

    assert tensor.shape == (1, 3, 80, 80)
    assert diagnostics["source_crop_size"]["width"] > 0
    assert diagnostics["source_crop_size"]["height"] > 0
    assert diagnostics["resized_crop_size"] == {
        "width": 80,
        "height": 80,
    }
    assert diagnostics["pixel_range_bgr"] == {
        "min": [100, 100, 100],
        "max": [100, 100, 100],
    }
    assert diagnostics["mean_bgr"] == [100.0, 100.0, 100.0]
    assert diagnostics["model_input"]["shape"] == [1, 3, 80, 80]
    assert diagnostics["model_input"]["dtype"] == "float32"
    assert diagnostics["model_input"]["min"] == pytest.approx(100.0)
    assert diagnostics["model_input"]["max"] == pytest.approx(100.0)
    assert not any(
        isinstance(value, np.ndarray)
        for value in diagnostics.values()
    )
