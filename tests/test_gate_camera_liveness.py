import time

import cv2
import numpy as np

from backend.modules.gate_camera_service import GateCameraService


class FakeCapture:
    def __init__(self, index, frame_value=37):
        self.index = index
        self.frame_value = frame_value
        self.released = False

    def isOpened(self):
        return True

    def set(self, *args):
        return True

    def read(self):
        if self.released:
            return False, None
        frame = np.full((240, 320, 3), self.frame_value, dtype=np.uint8)
        return True, frame

    def release(self):
        self.released = True


def wait_until(predicate, timeout=4):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def install_fake_camera(monkeypatch):
    captures = []

    def fake_video_capture(index, *args):
        capture = FakeCapture(index)
        captures.append(capture)
        return capture

    monkeypatch.setattr(
        "backend.modules.gate_camera_service.cv2.VideoCapture",
        fake_video_capture,
    )
    return captures


def test_original_frame_reaches_yunet_and_pad_unchanged(monkeypatch):
    install_fake_camera(monkeypatch)
    observed = {"yunet_frame_id": None, "pad_frame_id": None}

    class FakeYuNet:
        def detect(self, frame):
            assert np.all(frame == 37)
            observed["yunet_frame_id"] = id(frame)
            return [(60, 40, 80, 90)]

    class FakePAD:
        def predict(self, frame, bbox):
            assert np.all(frame == 37), "PAD received an annotated/modified frame"
            observed["pad_frame_id"] = id(frame)
            assert bbox == (60, 40, 80, 90)
            return {
                "status": "scored_not_calibrated",
                "model": "FakePAD",
                "predicted_class": "live",
                "confidence": 0.9,
                "live_score": 0.9,
                "probabilities": {
                    "live": 0.9,
                    "print_attack": 0.05,
                    "replay_attack": 0.05,
                },
            }

    service = GateCameraService(
        face_detector_factory=FakeYuNet,
        face_liveness_factory=FakePAD,
    )
    service.start()

    try:
        assert wait_until(
            lambda: service.get_status()["liveness_counts"]["scored"] > 0
        )
        status = service.get_status()
        assert status["face_detection_available"] is True
        assert status["liveness_available"] is True
        assert status["liveness_status"] == "ready"
        assert observed["yunet_frame_id"] == observed["pad_frame_id"]
        assert service.get_latest_jpeg()[0] is not None
    finally:
        service.stop()


def test_each_detected_face_is_scored_independently(monkeypatch):
    install_fake_camera(monkeypatch)
    received_boxes = []

    class FakeYuNet:
        def detect(self, frame):
            return [
                (20, 30, 50, 60),
                (140, 50, 70, 80),
            ]

    class FakePAD:
        def predict(self, frame, bbox):
            received_boxes.append(bbox)
            return {
                "status": "scored_not_calibrated",
                "model": "FakePAD",
                "predicted_class": "live",
                "confidence": 0.8,
                "live_score": 0.8,
                "probabilities": {
                    "live": 0.8,
                    "print_attack": 0.1,
                    "replay_attack": 0.1,
                },
            }

    service = GateCameraService(
        face_detector_factory=FakeYuNet,
        face_liveness_factory=FakePAD,
    )
    service.start()

    try:
        assert wait_until(
            lambda: service.get_status()["liveness_counts"]["scored"] >= 2
        )
        status = service.get_status()
        assert status["faces_detected"] == 2
        assert len(status["latest_liveness_results"]) == 2
        assert [item["face_index"] for item in status["latest_liveness_results"]] == [1, 2]
        assert status["liveness_counts"]["live"] == status["liveness_counts"]["scored"]
        assert set(received_boxes).issubset({
            (20, 30, 50, 60),
            (140, 50, 70, 80),
        })
    finally:
        service.stop()


def test_pad_initialization_failure_does_not_stop_camera_stream(monkeypatch):
    install_fake_camera(monkeypatch)

    class FakeYuNet:
        def detect(self, frame):
            return [(60, 40, 80, 90)]

    def broken_pad_factory():
        raise RuntimeError("PAD initialization test failure")

    service = GateCameraService(
        face_detector_factory=FakeYuNet,
        face_liveness_factory=broken_pad_factory,
    )
    service.start()

    try:
        assert wait_until(
            lambda: service.get_status()["frames_processed"] > 0
            and service.get_status()["liveness_status"] == "unavailable"
        )
        status = service.get_status()
        jpeg, sequence = service.get_latest_jpeg()

        assert status["running"] is True
        assert status["frames_processed"] > 0
        assert status["liveness_available"] is False
        assert "PAD initialization test failure" in status["liveness_error"]
        assert status["liveness_counts"]["failed"] > 0
        assert jpeg is not None
        assert sequence > 0
    finally:
        service.stop()


def test_pad_inference_error_is_counted_and_stream_continues(monkeypatch):
    install_fake_camera(monkeypatch)

    class FakeYuNet:
        def detect(self, frame):
            return [(20, 30, 50, 60)]

    class BrokenInferencePAD:
        def predict(self, frame, bbox):
            raise RuntimeError("PAD inference test failure")

    service = GateCameraService(
        face_detector_factory=FakeYuNet,
        face_liveness_factory=BrokenInferencePAD,
    )
    service.start()

    try:
        assert wait_until(
            lambda: service.get_status()["liveness_counts"]["failed"] > 0
        )
        status = service.get_status()
        jpeg, sequence = service.get_latest_jpeg()

        assert status["running"] is True
        assert status["liveness_status"] == "ready"
        assert status["liveness_counts"]["scored"] == 0
        assert status["liveness_counts"]["failed"] > 0
        assert status["latest_liveness_results"][0]["status"] == "inference_error"
        assert "PAD inference test failure" in status["latest_liveness_results"][0]["error"]
        assert jpeg is not None
        assert sequence > 0
    finally:
        service.stop()



def test_tracking_retains_boxes_for_short_grace_only():
    service = GateCameraService()
    box = (40, 50, 60, 70)

    service._face_count = 1
    assert service._update_face_tracking([box], now=10.0) == []
    assert service.get_status()["face_presence_state"] == "detected"

    service._face_count = 0
    assert service._update_face_tracking([], now=10.2) == [box]

    status = service.get_status()
    assert status["faces_detected"] == 0
    assert status["faces_tracked"] == 1
    assert status["face_presence_state"] == "tracked"

    assert service._update_face_tracking([], now=10.501) == []
    status = service.get_status()
    assert status["faces_tracked"] == 0
    assert status["face_presence_state"] == "none"


def test_new_detection_replaces_the_retained_box():
    service = GateCameraService()
    first_box = (20, 30, 40, 50)
    second_box = (100, 110, 60, 70)

    assert service._update_face_tracking([first_box], now=20.0) == []
    assert service._update_face_tracking([], now=20.1) == [first_box]
    assert service._update_face_tracking([second_box], now=20.2) == []
    assert service._update_face_tracking([], now=20.3) == [second_box]


def test_detector_unavailability_clears_retained_boxes():
    service = GateCameraService()
    box = (20, 30, 40, 50)

    assert service._update_face_tracking([box], now=30.0) == []
    assert service._update_face_tracking(
        [],
        detection_available=False,
        now=30.1,
    ) == []
    assert service._update_face_tracking([], now=30.2) == []
    assert service.get_status()["faces_tracked"] == 0


def test_tracked_boxes_are_not_passed_to_pad(monkeypatch):
    install_fake_camera(monkeypatch)
    received_boxes = []

    class OneDetectionThenNoDetection:
        def __init__(self):
            self.calls = 0

        def detect(self, frame):
            self.calls += 1
            time.sleep(0.02)
            if self.calls == 1:
                return [(60, 40, 80, 90)]
            return []

    class RecordingPAD:
        def predict(self, frame, bbox):
            received_boxes.append(bbox)
            return {
                "status": "scored_not_calibrated",
                "model": "FakePAD",
                "predicted_class": "live",
                "confidence": 0.9,
                "live_score": 0.9,
                "probabilities": {
                    "live": 0.9,
                    "print_attack": 0.05,
                    "replay_attack": 0.05,
                },
            }

    service = GateCameraService(
        face_detector_factory=OneDetectionThenNoDetection,
        face_liveness_factory=RecordingPAD,
    )
    service.start()

    try:
        assert wait_until(
            lambda: service.get_status()["faces_tracked"] == 1
        )
        status = service.get_status()

        assert status["faces_detected"] == 0
        assert status["faces_tracked"] == 1
        assert status["face_presence_state"] == "tracked"
        assert status["latest_liveness_results"] == []
        assert received_boxes == [(60, 40, 80, 90)]
    finally:
        service.stop()
