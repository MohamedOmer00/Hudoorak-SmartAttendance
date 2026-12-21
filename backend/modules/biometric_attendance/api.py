from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.modules.attendance.api import (
    AttendanceAdminPrincipal,
    _require_admin_permission,
)
from .application import BiometricAttendanceError
from .contracts import BiometricAttendanceCommand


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
                "ready": bool(safe_service_readiness.get("pad", {}).get("ready")),
                "calibrated": bool(safe_service_readiness.get("pad", {}).get("calibrated")),
            },
            "face_recognition": {
                "provider": service_readiness.get("face_recognition", {}).get("provider"),
                "model_version": service_readiness.get("face_recognition", {}).get("model_version"),
                "ready": bool(safe_service_readiness.get("face_recognition", {}).get("ready")),
                "calibrated": bool(safe_service_readiness.get("face_recognition", {}).get("calibrated")),
            },
        }

    frame_ready = bool(
        safe_service_readiness
        and safe_service_readiness.get("frame_source", {}).get("ready")
    )
    pad_ready = bool(
        service_readiness
        and service_readiness.get("pad", {}).get("ready")
        and service_readiness.get("pad", {}).get("calibrated")
    )
    recognition_ready = bool(
        service_readiness
        and service_readiness.get("face_recognition", {}).get("ready")
        and service_readiness.get("face_recognition", {}).get("calibrated")
    )
    enabled = bool(
        service_readiness
        and service_readiness.get("automatic_attendance_enabled")
        and frame_ready
        and pad_ready
        and recognition_ready
    )
    blockers = []
    if not frame_ready:
        blockers.append("مصدر الإطارات الخام متعدد الإطارات وربطه بكاميرا قاعة معتمدة غير جاهز.")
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
        "face_recognition_ready": bool(
            service_readiness
            and service_readiness.get("face_recognition", {}).get("ready")
            and service_readiness.get("face_recognition", {}).get("calibrated")
        ),
        "service_contract_loaded": service is not None,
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
