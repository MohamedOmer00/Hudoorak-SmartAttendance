import time

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.modules.gate_camera_service import GateCameraService
from backend.modules.gate_camera import router


class FakeCapture:
    def __init__(self, index, opened=True):
        self.index = index
        self.opened = opened
        self.released = False
        self.release_count = 0

    def isOpened(self):
        return self.opened

    def set(self, *args):
        return True

    def read(self):
        if not self.opened or self.released:
            return False, None
        return True, np.zeros((480, 640, 3), dtype=np.uint8)

    def release(self):
        self.released = True
        self.release_count += 1


def wait_until(predicate, timeout=3):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def test_camera_starts_and_processes_frames(monkeypatch):
    captures = []

    def fake_video_capture(index, *args):
        capture = FakeCapture(index)
        captures.append(capture)
        return capture

    monkeypatch.setattr(
        "backend.modules.gate_camera_service.cv2.VideoCapture",
        fake_video_capture,
    )

    service = GateCameraService(camera_index=0)
    monkeypatch.setattr(service, "_detect_faces", lambda frame: 0)

    result = service.start()
    assert result["status"] in {"starting", "running"}

    assert wait_until(
        lambda: service.get_status()["frames_processed"] > 0
    )

    status = service.get_status()
    assert status["running"] is True
    assert status["frames_processed"] > 0
    assert status["frame_sequence"] > 0
    assert len(captures) == 1

    service.stop()
    assert captures[0].released is True


def test_camera_does_not_open_twice(monkeypatch):
    captures = []

    def fake_video_capture(index, *args):
        capture = FakeCapture(index)
        captures.append(capture)
        return capture

    monkeypatch.setattr(
        "backend.modules.gate_camera_service.cv2.VideoCapture",
        fake_video_capture,
    )

    service = GateCameraService(camera_index=0)
    monkeypatch.setattr(service, "_detect_faces", lambda frame: 0)

    service.start()
    assert wait_until(lambda: service.get_status()["running"])

    service.start()
    assert len(captures) == 1

    service.stop()


def test_camera_stop_releases_capture(monkeypatch):
    captures = []

    def fake_video_capture(index, *args):
        capture = FakeCapture(index)
        captures.append(capture)
        return capture

    monkeypatch.setattr(
        "backend.modules.gate_camera_service.cv2.VideoCapture",
        fake_video_capture,
    )

    service = GateCameraService(camera_index=0)
    monkeypatch.setattr(service, "_detect_faces", lambda frame: 0)

    service.start()
    assert wait_until(lambda: service.get_status()["running"])

    result = service.stop()

    assert result["status"] == "stopped"
    assert result["running"] is False
    assert captures[0].released is True
    assert captures[0].release_count == 1


def test_camera_open_failure_is_reported(monkeypatch):
    captures = []

    def fake_video_capture(index, *args):
        capture = FakeCapture(index, opened=False)
        captures.append(capture)
        return capture

    monkeypatch.setattr(
        "backend.modules.gate_camera_service.cv2.VideoCapture",
        fake_video_capture,
    )

    service = GateCameraService(camera_index=0)
    service.start()

    assert wait_until(
        lambda: service.get_status()["status"] == "error"
    )

    status = service.get_status()
    assert status["running"] is False
    assert "Could not open camera" in status["error"]
    assert captures[0].released is True


class FakeAPIService:
    def __init__(self):
        self.running = False

    def get_status(self):
        return {
            "status": "running" if self.running else "stopped",
            "camera_index": 0,
            "running": self.running,
            "frames_processed": 1,
            "faces_detected": 0,
            "frame_sequence": 1,
            "error": None,
        }

    def start(self):
        self.running = True
        return self.get_status()

    def stop(self):
        self.running = False
        return self.get_status()

    def stream_frames(self):
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n"
            b"fake-jpeg\r\n"
        )


@pytest.fixture
def api_client():
    app = FastAPI()
    app.include_router(router)
    app.state.gate_camera = FakeAPIService()

    return TestClient(
        app,
        client=("127.0.0.1", 12345),
    )


def test_api_camera_status(api_client):
    response = api_client.get("/api/gate-camera/status")
    assert response.status_code == 200
    assert response.json()["status"] == "stopped"


def test_api_camera_start_and_stop(api_client):
    start = api_client.post("/api/gate-camera/start")
    assert start.status_code == 200
    assert start.json()["running"] is True

    stop = api_client.post("/api/gate-camera/stop")
    assert stop.status_code == 200
    assert stop.json()["running"] is False


def test_api_camera_stream(api_client):
    api_client.post("/api/gate-camera/start")

    response = api_client.get("/api/gate-camera/stream")

    assert response.status_code == 200
    assert "multipart/x-mixed-replace" in response.headers["content-type"]
    assert b"fake-jpeg" in response.content


def test_api_stream_rejects_stopped_camera(api_client):
    response = api_client.get("/api/gate-camera/stream")
    assert response.status_code == 409


def test_api_rejects_non_local_client():
    app = FastAPI()
    app.include_router(router)
    app.state.gate_camera = FakeAPIService()

    client = TestClient(
        app,
        client=("192.0.2.10", 12345),
    )

    response = client.get("/api/gate-camera/status")
    assert response.status_code == 403


def test_camera_uses_yunet_detector_and_reports_face_count(monkeypatch):
    captures = []

    def fake_video_capture(index, *args):
        capture = FakeCapture(index)
        captures.append(capture)
        return capture

    class FakeYuNetDetector:
        def detect(self, frame):
            return [(100, 80, 120, 140)]

    monkeypatch.setattr(
        "backend.modules.gate_camera_service.cv2.VideoCapture",
        fake_video_capture,
    )

    service = GateCameraService(
        camera_index=0,
        face_detector_factory=FakeYuNetDetector,
    )
    service.start()

    assert wait_until(
        lambda: service.get_status()["frames_processed"] > 0
        and service.get_status()["faces_detected"] == 1
    )

    status = service.get_status()
    assert status["running"] is True
    assert status["face_detection_available"] is True
    assert status["face_detection_error"] is None
    assert status["faces_detected"] == 1
    assert service.get_latest_jpeg()[0] is not None

    service.stop()
    assert captures[0].released is True


def test_camera_stream_continues_when_yunet_initialization_fails(monkeypatch):
    captures = []

    def fake_video_capture(index, *args):
        capture = FakeCapture(index)
        captures.append(capture)
        return capture

    def broken_detector_factory():
        raise RuntimeError("YuNet test initialization failure")

    monkeypatch.setattr(
        "backend.modules.gate_camera_service.cv2.VideoCapture",
        fake_video_capture,
    )

    service = GateCameraService(
        camera_index=0,
        face_detector_factory=broken_detector_factory,
    )
    service.start()

    assert wait_until(
        lambda: service.get_status()["frames_processed"] > 0
    )

    status = service.get_status()
    assert status["running"] is True
    assert status["frames_processed"] > 0
    assert status["face_detection_available"] is False
    assert "YuNet test initialization failure" in status["face_detection_error"]
    assert service.get_latest_jpeg()[0] is not None

    service.stop()
    assert captures[0].released is True
