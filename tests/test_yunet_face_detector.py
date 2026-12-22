import numpy as np
import pytest
import cv2

from backend.modules.face_detection import YuNetFaceDetector


def test_yunet_model_file_must_exist(tmp_path):
    missing_model = tmp_path / "missing.onnx"

    with pytest.raises(FileNotFoundError, match="YuNet model file"):
        YuNetFaceDetector(model_path=missing_model)


def test_yunet_requires_opencv_face_detector_api(tmp_path, monkeypatch):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"fake-model")
    monkeypatch.delattr(cv2, "FaceDetectorYN", raising=False)

    with pytest.raises(RuntimeError, match="FaceDetectorYN"):
        YuNetFaceDetector(model_path=model)


def test_yunet_loads_and_returns_face_boxes(tmp_path, monkeypatch):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"fake-model")

    class FakeDetector:
        def __init__(self):
            self.input_size = None

        def setInputSize(self, size):
            self.input_size = size

        def detect(self, frame):
            faces = np.array(
                [[10, 20, 30, 40, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]],
                dtype=np.float32,
            )
            return 1, faces

    fake_detector = FakeDetector()

    class FakeFaceDetectorYN:
        @staticmethod
        def create(*args):
            return fake_detector

    monkeypatch.setattr(cv2, "FaceDetectorYN", FakeFaceDetectorYN, raising=False)

    detector = YuNetFaceDetector(model_path=model)
    boxes = detector.detect(np.zeros((480, 640, 3), dtype=np.uint8))

    assert fake_detector.input_size == (640, 480)
    assert boxes == [(10.0, 20.0, 30.0, 40.0)]


def test_yunet_returns_empty_list_when_no_face_is_found(tmp_path, monkeypatch):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"fake-model")

    class FakeDetector:
        def setInputSize(self, size):
            pass

        def detect(self, frame):
            return 0, None

    class FakeFaceDetectorYN:
        @staticmethod
        def create(*args):
            return FakeDetector()

    monkeypatch.setattr(cv2, "FaceDetectorYN", FakeFaceDetectorYN, raising=False)

    detector = YuNetFaceDetector(model_path=model)
    assert detector.detect(np.zeros((240, 320, 3), dtype=np.uint8)) == []



def test_yunet_default_score_threshold_is_0_5(tmp_path, monkeypatch):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"fake-model")
    captured = {}

    class FakeDetector:
        def setInputSize(self, size):
            pass

        def detect(self, frame):
            return 0, None

    class FakeFaceDetectorYN:
        @staticmethod
        def create(*args):
            captured["args"] = args
            return FakeDetector()

    monkeypatch.setattr(cv2, "FaceDetectorYN", FakeFaceDetectorYN, raising=False)

    YuNetFaceDetector(model_path=model)

    assert captured["args"][3] == 0.5
    assert captured["args"][4] == 0.3
    assert captured["args"][5] == 5000
