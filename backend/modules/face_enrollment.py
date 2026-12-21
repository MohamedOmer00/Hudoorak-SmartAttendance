from __future__ import annotations

import os
import threading
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from typing import Literal

import cv2
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, func
from sqlalchemy.orm import Session

from backend.models.biometric_consent import BiometricConsent
from backend.models.face_embedding import FaceEmbedding
from backend.models.student import Student
from backend.modules.local_admin import _session, require_local_admin


router = APIRouter(prefix="/api/local-admin", tags=["Local biometric enrollment"])
PURPOSE = "face_recognition"
POLICY_VERSION = os.getenv("HUDOORAK_BIOMETRIC_POLICY_VERSION", "local-dev-draft-1")
MODEL_NAME = "buffalo_l"
_ANALYZER = None
_ANALYZER_LOCK = threading.Lock()


class ConsentCapture(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_code: str = Field(min_length=1, max_length=64)
    student_confirmed: Literal[True]
    confirmation_method: Literal["paper_form", "in_person_witnessed"]
    evidence_reference: str = Field(min_length=4, max_length=160)


class EnrollmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_code: str = Field(min_length=1, max_length=64)


def _student_or_404(db: Session, student_id: int, student_code: str) -> Student:
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    if student.student_code != student_code:
        raise HTTPException(status_code=422, detail="Student code does not match this student record.")
    if student.status != "active":
        raise HTTPException(status_code=409, detail="Only active students can use face enrollment.")
    return student


def _latest_consent(db: Session, student_id: int) -> BiometricConsent | None:
    return db.scalar(
        select(BiometricConsent)
        .where(
            BiometricConsent.student_id == student_id,
            BiometricConsent.purpose == PURPOSE,
        )
        .order_by(BiometricConsent.recorded_at.desc(), BiometricConsent.id.desc())
        .limit(1)
    )


def _get_analyzer():
    global _ANALYZER
    if _ANALYZER is not None:
        return _ANALYZER
    with _ANALYZER_LOCK:
        if _ANALYZER is None:
            try:
                from insightface.app import FaceAnalysis
                analyzer = FaceAnalysis(name=MODEL_NAME)
                analyzer.prepare(ctx_id=-1, det_size=(640, 640))
                _ANALYZER = analyzer
            except Exception as exc:
                raise HTTPException(
                    status_code=503,
                    detail=f"InsightFace could not be initialized: {type(exc).__name__}: {exc}",
                ) from exc
    return _ANALYZER


def _extract_embedding(jpeg_bytes: bytes) -> np.ndarray:
    encoded = np.frombuffer(jpeg_bytes, dtype=np.uint8)
    frame = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    if frame is None or frame.size == 0:
        raise HTTPException(status_code=422, detail="The camera frame is not a valid image.")

    try:
        faces = _get_analyzer().get(frame)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Face analysis failed: {type(exc).__name__}.") from exc

    if len(faces) == 0:
        raise HTTPException(status_code=422, detail="No face was detected. Center your face and try again.")
    if len(faces) != 1:
        raise HTTPException(status_code=422, detail="Exactly one face must be visible during enrollment.")

    face = faces[0]
    box = np.asarray(face.bbox, dtype=np.float32)
    if box.shape != (4,):
        raise HTTPException(status_code=422, detail="The detected face box is invalid.")
    x1, y1, x2, y2 = [int(round(float(v))) for v in box]
    height, width = frame.shape[:2]
    x1, x2 = max(0, x1), min(width, x2)
    y1, y2 = max(0, y1), min(height, y2)
    if x2 - x1 < 100 or y2 - y1 < 100:
        raise HTTPException(status_code=422, detail="Face is too small. Move closer to the camera.")

    crop = frame[y1:y2, x1:x2]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    detection_score = float(getattr(face, "det_score", 0.0))
    if detection_score < 0.80:
        raise HTTPException(status_code=422, detail="Face detection confidence is too low.")
    if blur_score < 35.0:
        raise HTTPException(status_code=422, detail="The face image is blurred. Hold still and improve lighting.")
    if brightness < 35.0 or brightness > 220.0:
        raise HTTPException(status_code=422, detail="Lighting is unsuitable. Adjust the light and try again.")

    embedding = np.asarray(getattr(face, "embedding", None), dtype=np.float32)
    if embedding.shape != (512,) or not np.all(np.isfinite(embedding)):
        raise HTTPException(status_code=422, detail="InsightFace returned an invalid embedding; expected 512 finite values.")
    norm = float(np.linalg.norm(embedding))
    if norm <= 1e-12:
        raise HTTPException(status_code=422, detail="The generated embedding has zero magnitude.")
    embedding = (embedding / norm).astype(np.float32)
    return embedding


def _model_version() -> str:
    try:
        package_version = version("insightface")
    except PackageNotFoundError:
        package_version = "unknown"
    # The exact buffalo_l weight-file revision has not been established locally.
    return f"insightface-{package_version}; buffalo_l-weights-unversioned"


@router.get("/biometric-policy")
def get_biometric_policy(_: str = Depends(require_local_admin)):
    return {
        "policy_version": POLICY_VERSION,
        "policy_status": "local_development_draft",
        "purpose": PURPOSE,
        "notice": (
            "The system extracts and stores a numerical face template for local attendance identification. "
            "The captured camera frame is processed in memory and is not saved as an image. "
            "The student may withdraw consent; withdrawal removes stored face templates while keeping the consent audit record."
        ),
        "important_limitations": [
            "This local-development notice is not an institutionally approved legal/privacy policy.",
            "Automated liveness and presentation-attack detection are not implemented in this prototype.",
            "Do not use this prototype for production or enroll another person without their informed, explicit consent."
        ],
    }


@router.post("/students/{student_id}/biometric-consent", status_code=status.HTTP_201_CREATED)
def record_student_consent(
    student_id: int,
    payload: ConsentCapture,
    username: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    student = _student_or_404(db, student_id, payload.student_code)
    latest = _latest_consent(db, student.id)
    if latest is not None and latest.action == "granted":
        raise HTTPException(status_code=409, detail="A current consent grant already exists.")

    now = datetime.now(timezone.utc)
    row = BiometricConsent(
        student_id=student.id,
        purpose=PURPOSE,
        action="granted",
        policy_version=POLICY_VERSION,
        source="student_confirmed_in_person",
        student_confirmed=True,
        confirmation_method=payload.confirmation_method,
        witnessed_by=username,
        evidence_reference=payload.evidence_reference.strip(),
        student_confirmed_at=now,
    )
    db.add(row)
    try:
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        raise
    return {
        "consent_id": row.id,
        "student_id": student.id,
        "purpose": PURPOSE,
        "action": row.action,
        "policy_version": row.policy_version,
        "confirmation_method": row.confirmation_method,
        "witnessed_by": row.witnessed_by,
        "evidence_reference": row.evidence_reference,
        "recorded_at": row.recorded_at,
        "note": "The administrator records the student's explicit in-person confirmation; this endpoint does not authenticate the student electronically.",
    }


@router.post("/students/{student_id}/face-enrollment", status_code=status.HTTP_201_CREATED)
def enroll_face_from_gate_camera(
    student_id: int,
    payload: EnrollmentRequest,
    request: Request,
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    # This opt-in is intentionally required because production-grade liveness is not implemented.
    if os.getenv("HUDOORAK_ENABLE_NON_LIVE_ENROLLMENT") != "1":
        raise HTTPException(
            status_code=503,
            detail="Enrollment is disabled: liveness detection is not implemented. For isolated local development only, set HUDOORAK_ENABLE_NON_LIVE_ENROLLMENT=1 before starting the server.",
        )

    student = _student_or_404(db, student_id, payload.student_code)
    latest = _latest_consent(db, student.id)
    if latest is None or latest.action != "granted" or not latest.student_confirmed:
        raise HTTPException(status_code=403, detail="A current, student-confirmed biometric consent is required.")

    existing = db.scalar(
        select(FaceEmbedding.id).where(
            FaceEmbedding.student_id == student.id,
            FaceEmbedding.is_active.is_(True),
        ).limit(1)
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="An active face template already exists. Withdraw consent before replacing it.")

    camera = getattr(request.app.state, "gate_camera", None)
    if camera is None or not camera.get_status().get("running"):
        raise HTTPException(status_code=409, detail="Start the existing gate camera before enrollment.")
    jpeg_bytes, frame_sequence = camera.get_latest_jpeg()
    if not jpeg_bytes or not frame_sequence:
        raise HTTPException(status_code=409, detail="No camera frame is available yet.")

    embedding = _extract_embedding(jpeg_bytes)
    row = FaceEmbedding(
        student_id=student.id,
        consent_id=latest.id,
        model_name=MODEL_NAME,
        model_version=_model_version(),
        embedding_data=embedding.tobytes(),
        embedding_dimension=512,
        embedding_dtype="float32",
        is_normalized=True,
        is_active=True,
    )
    db.add(row)
    try:
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        raise

    return {
        "embedding_id": row.id,
        "student_id": student.id,
        "consent_id": latest.id,
        "model_name": row.model_name,
        "model_version": row.model_version,
        "embedding_dimension": row.embedding_dimension,
        "embedding_dtype": row.embedding_dtype,
        "is_normalized": row.is_normalized,
        "camera_frame_sequence": int(frame_sequence),
        "original_image_saved": False,
        "attendance_recorded": False,
        "liveness": "not_implemented_development_only",
    }


@router.post("/students/{student_id}/biometric-consent/withdraw")
def withdraw_student_consent(
    student_id: int,
    payload: ConsentCapture,
    username: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    student = _student_or_404(db, student_id, payload.student_code)
    latest = _latest_consent(db, student.id)
    if latest is None or latest.action != "granted":
        raise HTTPException(status_code=409, detail="There is no current consent grant to withdraw.")

    granted_ids = select(BiometricConsent.id).where(
        BiometricConsent.student_id == student.id,
        BiometricConsent.purpose == PURPOSE,
        BiometricConsent.action == "granted",
    )
    deleted = db.execute(
        delete(FaceEmbedding).where(
            FaceEmbedding.student_id == student.id,
            FaceEmbedding.consent_id.in_(granted_ids),
        )
    ).rowcount or 0

    row = BiometricConsent(
        student_id=student.id,
        purpose=PURPOSE,
        action="withdrawn",
        policy_version=POLICY_VERSION,
        source="student_withdrawal_confirmed_in_person",
        student_confirmed=True,
        confirmation_method=payload.confirmation_method,
        witnessed_by=username,
        evidence_reference=payload.evidence_reference.strip(),
        student_confirmed_at=datetime.now(timezone.utc),
    )
    db.add(row)
    try:
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        raise

    return {
        "consent_id": row.id,
        "student_id": student.id,
        "action": "withdrawn",
        "deleted_face_templates": int(deleted),
        "consent_audit_record_retained": True,
    }


@router.get("/students/{student_id}/biometric-status")
def get_student_biometric_status(
    student_id: int,
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    latest = _latest_consent(db, student.id)
    active_count = db.scalar(
        select(func.count()).select_from(FaceEmbedding).where(
            FaceEmbedding.student_id == student.id,
            FaceEmbedding.is_active.is_(True),
        )
    ) or 0
    return {
        "student_id": student.id,
        "latest_consent_action": latest.action if latest else None,
        "consent_confirmed": bool(latest.student_confirmed) if latest else False,
        "active_face_templates": int(active_count),
    }
