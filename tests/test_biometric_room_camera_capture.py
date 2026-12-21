from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest

from backend.modules.biometric_attendance.frame_source import (
    CameraCaptureError,
    SqlAlchemyOpenCVRawFrameSource,
)


class FakeSession:
    def __init__(self, values):
        self.values = list(values)

    def scalar(self, _statement):
        if not self.values:
            raise AssertionError("Unexpected database lookup.")
        return self.values.pop(0)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class FakeCamera:
    camera_index = 0

    def __init__(self):
        self.capture_calls = 0
        self.frames = [
            (index, datetime.now(timezone.utc) + timedelta(milliseconds=index), np.full((8, 8, 3), 27, dtype=np.uint8))
            for index in range(1, 6)
        ]

    def get_status(self):
        return {"running": True}

    def capture_raw_frames(self, *, count, timeout):
        assert count == 5
        assert timeout > 0
        self.capture_calls += 1
        return tuple(self.frames)


class FakeSessionFactory:
    def __init__(self, values):
        self.values = values

    def __call__(self):
        return FakeSession(self.values)


def make_source(*, lecture_room_id=12, token="camera-secret"):
    now = datetime.now(timezone.utc)
    device = SimpleNamespace(
        device_id="bio_cam_test",
        organization_id=7,
        branch_id=3,
        room_id=12,
        camera_index=0,
        credential_digest=hashlib.sha256(token.encode("ascii")).hexdigest(),
        status="active",
        revoked_at=None,
        expires_at=now + timedelta(hours=1),
    )
    organization = SimpleNamespace(status="active")
    branch = SimpleNamespace(status="active")
    room = SimpleNamespace(status="active")
    lecture = SimpleNamespace(
        status="scheduled",
        room_id=lecture_room_id,
    )
    camera = FakeCamera()
    sessions = FakeSessionFactory(
        [device, organization, branch, room, lecture]
    )
    return SqlAlchemyOpenCVRawFrameSource(camera, sessions), camera, token


def test_capture_requires_a_valid_device_proof_before_using_camera():
    source, camera, _token = make_source()

    with pytest.raises(CameraCaptureError):
        source.capture_batch(
            device_id="bio_cam_test",
            organization_id=7,
            branch_id=3,
            room_id=12,
            lecture_session_id=41,
            challenge_nonce="n" * 32,
            device_proof=b"wrong-secret",
        )

    assert camera.capture_calls == 0


def test_capture_binds_frames_to_approved_device_room_and_lecture_and_wipes_them():
    source, camera, token = make_source()
    nonce = "server-generated-nonce-" + ("x" * 32)

    batch = source.capture_batch(
        device_id="bio_cam_test",
        organization_id=7,
        branch_id=3,
        room_id=12,
        lecture_session_id=41,
        challenge_nonce=nonce,
        device_proof=token.encode("ascii"),
    )

    assert camera.capture_calls == 1
    assert batch.device_authorized is True
    assert batch.device_id == "bio_cam_test"
    assert batch.organization_id == 7
    assert batch.branch_id == 3
    assert batch.room_id == 12
    assert batch.lecture_session_id == 41
    assert batch.challenge_nonce == nonce
    assert len(batch.frames) == 5
    assert all(np.all(frame.image == 27) for frame in batch.frames)

    batch.wipe()
    assert all(np.count_nonzero(frame.image) == 0 for frame in batch.frames)


def test_capture_rejects_a_lecture_assigned_to_another_room():
    source, camera, token = make_source(lecture_room_id=99)

    with pytest.raises(CameraCaptureError, match="scope"):
        source.capture_batch(
            device_id="bio_cam_test",
            organization_id=7,
            branch_id=3,
            room_id=12,
            lecture_session_id=41,
            challenge_nonce="n" * 32,
            device_proof=token.encode("ascii"),
        )

    assert camera.capture_calls == 0
