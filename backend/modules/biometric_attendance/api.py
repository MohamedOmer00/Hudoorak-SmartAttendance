from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.models import BiometricCaptureDevice, LectureSession, Room
from backend.modules.attendance.application.device_provisioning import _write_audit
from backend.modules.attendance.api import (
    AttendanceAdminPrincipal,
    _require_admin_permission,
)
from .application import BiometricAttendanceError
from .contracts import BiometricAttendanceCommand
from .frame_source import CameraCaptureError


router = APIRouter(
    prefix="/api/v1/biometric/lecture-attendance",
    tags=["Biometric Lecture Attendance"],
)
_admin = _require_admin_permission("attendance.devices.manage")


class BiometricAttendanceAttemptInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lecture_session_id: int = Field(gt=0)
    device_id: str = Field(min_length=1, max_length=64)


def _readiness_payload(request: Request) -> dict:
    camera = getattr(request.app.state, "gate_camera", None)
    camera_status = camera.get_status() if camera is not None else {}
    service = getattr(request.app.state, "biometric_lecture_attendance", None)
    service_readiness = service.readiness() if service is not None else None
    raw_source = getattr(request.app.state, "biometric_frame_source", None)
    raw_source_readiness = raw_source.readiness() if raw_source is not None else None
    raw_capture_ready = bool(
        raw_source_readiness and raw_source_readiness.ready
    )
    pad_scoring_available = bool(camera_status.get("liveness_available"))

    safe_service_readiness = None
    if service_readiness:
        safe_service_readiness = {
            "automatic_attendance_enabled": bool(
                service_readiness.get("automatic_attendance_enabled")
            ),
            "frame_source": {
                "provider": service_readiness.get("frame_source", {}).get("provider"),
                "ready": bool(service_readiness.get("frame_source", {}).get("ready")),
            },
            "pad": {
                "provider": service_readiness.get("pad", {}).get("provider"),
                "model_version": service_readiness.get("pad", {}).get("model_version"),
                "ready": bool(service_readiness.get("pad", {}).get("ready")),
                "calibrated": bool(service_readiness.get("pad", {}).get("calibrated")),
            },
            "face_recognition": {
                "provider": service_readiness.get("face_recognition", {}).get("provider"),
                "model_version": service_readiness.get("face_recognition", {}).get("model_version"),
                "ready": bool(service_readiness.get("face_recognition", {}).get("ready")),
                "calibrated": bool(service_readiness.get("face_recognition", {}).get("calibrated")),
            },
        }

    frame_ready = bool(
        safe_service_readiness
        and safe_service_readiness["frame_source"]["ready"]
    )
    pad_ready = bool(
        safe_service_readiness
        and safe_service_readiness["pad"]["ready"]
        and safe_service_readiness["pad"]["calibrated"]
    )
    recognition_ready = bool(
        safe_service_readiness
        and safe_service_readiness["face_recognition"]["ready"]
        and safe_service_readiness["face_recognition"]["calibrated"]
    )
    enabled = bool(
        safe_service_readiness
        and safe_service_readiness["automatic_attendance_enabled"]
        and frame_ready
        and pad_ready
        and recognition_ready
    )

    blockers = []
    if not raw_capture_ready:
        blockers.append("مصدر التقاط الإطارات الخام غير جاهز؛ يجب تشغيل كاميرا القاعة المعتمدة.")
    elif not frame_ready:
        blockers.append("التقاط الإطارات الخام جاهز للاختبار، لكن مسار الحضور الآلي لم يُربط بمزودي PAD والتعرف.")
    if not pad_ready:
        blockers.append("لا يوجد مزود PAD جاهز ومعاير لاتخاذ قرار قبول؛ درجات MiniFASNetV2 الحالية غير معايرة.")
    if not recognition_ready:
        blockers.append("مزود مطابقة الوجوه لم يجتز الجاهزية والمعايرة.")
    if not pad_scoring_available:
        blockers.append("محرك تقييم PAD الحالي غير متاح حتى للتقييم التشخيصي.")

    return {
        "automatic_attendance_enabled": enabled,
        "camera": {
            "running": bool(camera_status.get("running")),
            "face_detection_available": bool(camera_status.get("face_detection_available")),
            "pad_scoring_available": pad_scoring_available,
            "pad_scoring_status": (
                "scoring_only_not_calibrated"
                if pad_scoring_available else "unavailable"
            ),
        },
        "pad_acceptance_ready": pad_ready,
        "face_recognition_ready": recognition_ready,
        "service_contract_loaded": service is not None,
        "raw_frame_capture": {
            "provider": raw_source_readiness.provider if raw_source_readiness else None,
            "ready": raw_capture_ready,
            "calibrated": False,
            "raw_images_persisted": False,
        },
        "service_readiness": safe_service_readiness,
        "blockers": blockers,
        "safety": {
            "no_automatic_attendance_write_while_disabled": True,
            "camera_images_persisted_by_this_status_endpoint": False,
        },
    }


@router.get("/status")
def biometric_lecture_attendance_status(
    request: Request,
    _: AttendanceAdminPrincipal = Depends(_admin),
):
    """Return sanitized readiness only; do not expose raw camera/PAD diagnostics."""
    return _readiness_payload(request)


@router.post("/attempt", status_code=201)
def attempt_biometric_lecture_attendance(
    payload: BiometricAttendanceAttemptInput,
    request: Request,
    actor: AttendanceAdminPrincipal = Depends(_admin),
):
    service = getattr(request.app.state, "biometric_lecture_attendance", None)
    readiness = _readiness_payload(request)
    if service is None or not readiness["automatic_attendance_enabled"]:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "AUTOMATIC_ATTENDANCE_DISABLED",
                "message": "الحضور الآلي غير مفعّل؛ لم يتم التقاط صورة أو التعرف على طالب أو كتابة سجل حضور.",
                "blockers": readiness["blockers"],
            },
        )

    command = BiometricAttendanceCommand(
        organization_id=actor.organization_id,
        branch_id=actor.branch_id,
        lecture_session_id=payload.lecture_session_id,
        device_id=payload.device_id,
    )
    try:
        with SessionLocal.begin() as db:
            result = service.record(db, command)
        return {
            "outcome": result.outcome,
            "attendance_id": result.attendance_id,
            "lecture_session_id": result.lecture_session_id,
            "student_term_enrollment_id": result.student_term_enrollment_id,
            "status": result.attendance_status,
            "recorded_at": result.recorded_at,
            "face_embedding_id": result.face_embedding_id,
            "consent_id": result.consent_id,
            "pad_provider": result.pad_provider,
            "pad_model_version": result.pad_model_version,
            "recognition_provider": result.recognition_provider,
            "recognition_model_version": result.recognition_model_version,
        }
    except BiometricAttendanceError as exc:
        raise HTTPException(
            status_code=exc.http_status,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "ATTENDANCE_DUPLICATE",
                "message": "سبق تسجيل حضور الطالب لهذه الجلسة الفعلية؛ منع قيد قاعدة البيانات التكرار.",
            },
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "ATTENDANCE_STORAGE_UNAVAILABLE",
                "message": "تعذر حفظ سجل الحضور الآلي.",
            },
        ) from exc

class CameraCaptureDeviceIssueInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    room_id: int = Field(gt=0)
    camera_index: int = Field(ge=0, le=32)
    expires_at: datetime


class CameraCaptureDeviceCredentialOutput(BaseModel):
    device_id: str
    token: str
    credential_version: int


class CameraCaptureDeviceRevokeOutput(BaseModel):
    device_id: str
    status: str = "revoked"


class CameraCaptureProbeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lecture_session_id: int = Field(gt=0)


def _parse_camera_device_proof(
    authorization: str | None,
    device_id: str | None,
) -> bytes:
    if not device_id or len(device_id) > 64 or not authorization:
        raise HTTPException(status_code=401, detail="Camera device authentication is required.")
    scheme, separator, token = authorization.partition(" ")
    if (
        not separator
        or scheme.lower() != "bearer"
        or not token
        or token != token.strip()
    ):
        raise HTTPException(status_code=401, detail="Camera device authentication is required.")
    try:
        proof = token.encode("ascii")
    except UnicodeEncodeError as exc:
        raise HTTPException(status_code=401, detail="Camera device authentication is required.") from exc
    if len(proof) > 256:
        raise HTTPException(status_code=401, detail="Camera device authentication is required.")
    return proof


@router.post(
    "/camera-devices",
    response_model=CameraCaptureDeviceCredentialOutput,
    status_code=201,
)
def issue_camera_capture_device(
    payload: CameraCaptureDeviceIssueInput,
    request: Request,
    actor: AttendanceAdminPrincipal = Depends(_admin),
):
    camera = getattr(request.app.state, "gate_camera", None)
    if camera is None or payload.camera_index != camera.camera_index:
        raise HTTPException(
            status_code=422,
            detail="camera_index must match the local camera index configured for this Hudoorak instance.",
        )
    expires_at = payload.expires_at
    if expires_at.tzinfo is None or expires_at.utcoffset() is None:
        raise HTTPException(status_code=422, detail="Credential expiry must include a timezone.")
    if expires_at.astimezone(timezone.utc) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="Credential expiry must be in the future.")

    token = "hud_bio_cam_" + secrets.token_urlsafe(32)
    device_id = "bio_cam_" + secrets.token_hex(16)
    digest = hashlib.sha256(token.encode("ascii")).hexdigest()
    try:
        with SessionLocal.begin() as db:
            room = db.scalar(
                select(Room).where(
                    Room.id == payload.room_id,
                    Room.organization_id == actor.organization_id,
                    Room.branch_id == actor.branch_id,
                    Room.status == "active",
                )
            )
            if room is None:
                raise HTTPException(status_code=404, detail="Active room was not found in this institution and branch.")

            device = BiometricCaptureDevice(
                device_id=device_id,
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                room_id=payload.room_id,
                camera_index=payload.camera_index,
                credential_digest=digest,
                credential_version=1,
                status="active",
                expires_at=expires_at.astimezone(timezone.utc),
                revoked_at=None,
            )
            db.add(device)
            db.flush()
            _write_audit(
                db,
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                actor_id=actor.user_id,
                action="biometric.camera_device.credential_issued",
                target_type="BIOMETRIC_CAPTURE_DEVICE",
                target_id=device_id,
                metadata={
                    "device_id": device_id,
                    "room_id": str(payload.room_id),
                    "camera_index": str(payload.camera_index),
                    "credential_version": "1",
                },
            )
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Camera device could not be registered.") from exc

    # The cleartext secret is returned once and is never persisted or logged.
    return CameraCaptureDeviceCredentialOutput(
        device_id=device_id,
        token=token,
        credential_version=1,
    )


@router.post(
    "/camera-devices/{device_id}:revoke",
    response_model=CameraCaptureDeviceRevokeOutput,
)
def revoke_camera_capture_device(
    device_id: str,
    actor: AttendanceAdminPrincipal = Depends(_admin),
):
    with SessionLocal.begin() as db:
        device = db.scalar(
            select(BiometricCaptureDevice).where(
                BiometricCaptureDevice.device_id == device_id,
                BiometricCaptureDevice.organization_id == actor.organization_id,
                BiometricCaptureDevice.branch_id == actor.branch_id,
            )
        )
        if device is None:
            raise HTTPException(status_code=404, detail="Camera device was not found in this scope.")
        if device.status != "revoked":
            device.status = "revoked"
            device.revoked_at = datetime.now(timezone.utc)
            _write_audit(
                db,
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                actor_id=actor.user_id,
                action="biometric.camera_device.revoked",
                target_type="BIOMETRIC_CAPTURE_DEVICE",
                target_id=device_id,
                metadata={"device_id": device_id},
            )
    return CameraCaptureDeviceRevokeOutput(device_id=device_id)


@router.post("/capture-probe")
def capture_room_camera_probe(
    payload: CameraCaptureProbeInput,
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    device_id: str | None = Header(default=None, alias="X-Device-ID"),
):
    """Authenticate a local room camera and capture fresh raw frames without returning them."""
    client = request.client
    if client is None or client.host not in {"127.0.0.1", "::1"}:
        raise HTTPException(
            status_code=403,
            detail="This local OpenCV camera adapter accepts capture requests from localhost only.",
        )
    proof = _parse_camera_device_proof(authorization, device_id)
    source = getattr(request.app.state, "biometric_frame_source", None)
    if source is None:
        raise HTTPException(status_code=503, detail="Room camera capture source is not configured.")

    with SessionLocal() as db:
        device = db.scalar(
            select(BiometricCaptureDevice).where(
                BiometricCaptureDevice.device_id == device_id
            )
        )
        if device is None or not hmac.compare_digest(
            device.credential_digest,
            hashlib.sha256(proof).hexdigest(),
        ):
            raise HTTPException(status_code=401, detail="Camera device is not registered or approved.")

        expires_at = device.expires_at
        if expires_at.tzinfo is None or expires_at.utcoffset() is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if (
            device.status != "active"
            or device.revoked_at is not None
            or expires_at.astimezone(timezone.utc) <= datetime.now(timezone.utc)
        ):
            raise HTTPException(status_code=403, detail="Camera device credential is inactive or expired.")

        lecture = db.scalar(
            select(LectureSession).where(
                LectureSession.id == payload.lecture_session_id,
                LectureSession.organization_id == device.organization_id,
                LectureSession.branch_id == device.branch_id,
            )
        )
        if lecture is None:
            raise HTTPException(status_code=404, detail="Lecture session was not found in this device scope.")
        if (
            lecture.status != "scheduled"
            or lecture.room_id is None
            or lecture.room_id != device.room_id
        ):
            raise HTTPException(status_code=409, detail="Camera device is not assigned to the lecture room.")

        organization_id = device.organization_id
        branch_id = device.branch_id
        room_id = device.room_id

    camera_status = source.readiness()
    if not camera_status.ready:
        raise HTTPException(status_code=503, detail="The approved room camera is not running.")

    challenge_nonce = secrets.token_urlsafe(32)
    try:
        batch = source.capture_batch(
            device_id=device_id,
            organization_id=organization_id,
            branch_id=branch_id,
            room_id=room_id,
            lecture_session_id=payload.lecture_session_id,
            challenge_nonce=challenge_nonce,
            device_proof=proof,
        )
    except CameraCaptureError as exc:
        raise HTTPException(status_code=403, detail="Camera device authentication or room binding failed.") from exc
    except (RuntimeError, TimeoutError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Fresh raw frames could not be captured from the room camera.") from exc

    try:
        if len(batch.frames) < 3:
            raise HTTPException(status_code=422, detail="Camera returned fewer than three raw frames.")
        timestamps = [frame.captured_at for frame in batch.frames]
        now = datetime.now(timezone.utc)
        ordered = all(
            batch.frames[index].sequence < batch.frames[index + 1].sequence
            and timestamps[index] < timestamps[index + 1]
            for index in range(len(batch.frames) - 1)
        )
        if any(value.tzinfo is None or value.utcoffset() is None for value in timestamps):
            raise HTTPException(status_code=422, detail="Camera frame timestamps must include timezone information.")
        last_capture = timestamps[-1].astimezone(timezone.utc)
        first_capture = timestamps[0].astimezone(timezone.utc)
        if (
            not ordered
            or now - last_capture > timedelta(seconds=3)
            or last_capture > now + timedelta(seconds=1)
            or last_capture - first_capture > timedelta(seconds=8)
        ):
            raise HTTPException(status_code=422, detail="Camera frames are stale, replayed, or out of sequence.")

        if (
            batch.device_id != device_id
            or batch.organization_id != organization_id
            or batch.branch_id != branch_id
            or batch.room_id != room_id
            or batch.lecture_session_id != payload.lecture_session_id
            or batch.challenge_nonce != challenge_nonce
            or batch.device_authorized is not True
            or len(batch.frames) < 3
        ):
            raise HTTPException(status_code=403, detail="Camera capture context validation failed.")

        return {
            "capture_status": "captured_in_memory",
            "device_id": device_id,
            "room_id": room_id,
            "lecture_session_id": payload.lecture_session_id,
            "frame_count": len(batch.frames),
            "first_sequence": batch.frames[0].sequence,
            "last_sequence": batch.frames[-1].sequence,
            "first_captured_at": batch.frames[0].captured_at,
            "last_captured_at": batch.frames[-1].captured_at,
            "challenge_correlation": hashlib.sha256(challenge_nonce.encode("ascii")).hexdigest()[:16],
            "raw_frames_persisted": False,
            "automatic_attendance_recorded": False,
        }
    finally:
        batch.wipe()

