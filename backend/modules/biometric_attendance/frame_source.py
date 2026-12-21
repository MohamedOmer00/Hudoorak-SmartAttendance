"""Room-bound OpenCV frame source.

Frames are copied into a bounded in-memory queue for one capture request. This
adapter never writes raw frames to disk or to the database.
"""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from backend.models import (
    BiometricCaptureDevice,
    Branch,
    Organization,
    Room,
    LectureSession,
)
from .contracts import (
    CapturedFrame,
    CapturedFrameBatch,
    ProviderReadiness,
)


class CameraCaptureError(RuntimeError):
    """A capture request failed closed."""


class SqlAlchemyOpenCVRawFrameSource:
    FRAME_COUNT = 5
    CAPTURE_TIMEOUT_SECONDS = 12.0

    def __init__(self, camera: Any, session_factory: Any):
        self.camera = camera
        self.session_factory = session_factory

    def readiness(self) -> ProviderReadiness:
        status = self.camera.get_status()
        ready = bool(status.get("running")) and callable(
            getattr(self.camera, "capture_raw_frames", None)
        )
        return ProviderReadiness(
            provider="opencv-local-raw-camera",
            model_version=None,
            ready=ready,
            calibrated=False,
            reason=None if ready else "الكاميرا المحلية متوقفة أو مصدر الإطارات الخام غير متاح.",
        )

    def capture_batch(
        self,
        *,
        device_id: str,
        organization_id: int,
        branch_id: int,
        room_id: int,
        lecture_session_id: int,
        challenge_nonce: str,
        device_proof: bytes | None = None,
    ) -> CapturedFrameBatch:
        if (
            not device_id
            or len(device_id) > 64
            or not challenge_nonce
            or len(challenge_nonce) < 24
            or not isinstance(device_proof, bytes)
            or not device_proof
            or len(device_proof) > 256
        ):
            raise CameraCaptureError("Camera device authentication is required.")

        supplied_digest = hashlib.sha256(device_proof).hexdigest()
        now = datetime.now(timezone.utc)

        with self.session_factory() as session:
            device = session.scalar(
                select(BiometricCaptureDevice).where(
                    BiometricCaptureDevice.device_id == device_id,
                    BiometricCaptureDevice.organization_id == organization_id,
                    BiometricCaptureDevice.branch_id == branch_id,
                    BiometricCaptureDevice.room_id == room_id,
                )
            )
            if device is None or not hmac.compare_digest(
                device.credential_digest, supplied_digest
            ):
                raise CameraCaptureError("Camera device is not registered or approved.")

            expires_at = device.expires_at
            if expires_at.tzinfo is None or expires_at.utcoffset() is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)

            if (
                device.status != "active"
                or device.revoked_at is not None
                or expires_at.astimezone(timezone.utc) <= now
                or device.camera_index != self.camera.camera_index
            ):
                raise CameraCaptureError("Camera device is inactive, expired, revoked, or not locally attached.")

            organization = session.scalar(
                select(Organization).where(
                    Organization.id == organization_id,
                    Organization.status == "active",
                )
            )
            branch = session.scalar(
                select(Branch).where(
                    Branch.id == branch_id,
                    Branch.organization_id == organization_id,
                    Branch.status == "active",
                )
            )
            room = session.scalar(
                select(Room).where(
                    Room.id == room_id,
                    Room.organization_id == organization_id,
                    Room.branch_id == branch_id,
                    Room.status == "active",
                )
            )
            lecture = session.scalar(
                select(LectureSession).where(
                    LectureSession.id == lecture_session_id,
                    LectureSession.organization_id == organization_id,
                    LectureSession.branch_id == branch_id,
                    LectureSession.room_id == room_id,
                    LectureSession.status == "scheduled",
                )
            )
            if (
                organization is None
                or branch is None
                or room is None
                or lecture is None
                or lecture.room_id != room_id
                or lecture.status != "scheduled"
            ):
                raise CameraCaptureError("Camera, room, or lecture scope is inactive or invalid.")

        if not self.readiness().ready:
            raise CameraCaptureError("The local room camera is not running.")

        raw_frames = self.camera.capture_raw_frames(
            count=self.FRAME_COUNT,
            timeout=self.CAPTURE_TIMEOUT_SECONDS,
        )
        try:
            frames = tuple(
                CapturedFrame(
                    sequence=sequence,
                    captured_at=captured_at,
                    image=image,
                )
                for sequence, captured_at, image in raw_frames
            )
            if len(frames) < 3:
                raise CameraCaptureError("The camera returned too few fresh frames.")

            return CapturedFrameBatch(
                device_id=device_id,
                organization_id=organization_id,
                branch_id=branch_id,
                room_id=room_id,
                lecture_session_id=lecture_session_id,
                challenge_nonce=challenge_nonce,
                device_authorized=True,
                frames=frames,
            )
        except Exception:
            for _, _, image in raw_frames:
                if hasattr(image, "fill"):
                    image.fill(0)
            raise
