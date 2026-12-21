"""Local-only biometric consent and embedding lifecycle service."""
from __future__ import annotations

import base64
import binascii

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models import BiometricConsent, FaceEmbedding, Student
from backend.models.local_gate_audit_event import LocalGateAuditEvent
from backend.modules.local_admin import require_local_admin

router = APIRouter(prefix="/api/local-admin", tags=["Local biometric consent"])


def _session():
    with SessionLocal() as db:
        yield db


def _require_local_sqlite(db: Session) -> None:
    if db.get_bind().dialect.name != "sqlite":
        raise HTTPException(status_code=503, detail="Biometric consent bootstrap is available only in the local SQLite MVP.")


def _latest_consent(db: Session, student_id: int, purpose: str):
    return db.scalar(
        select(BiometricConsent)
        .where(BiometricConsent.student_id == student_id,
               BiometricConsent.purpose == purpose)
        .order_by(BiometricConsent.recorded_at.desc(), BiometricConsent.id.desc())
        .limit(1)
    )


def _audit(db: Session, student: Student, actor_id: str, action: str,
           target_type: str, target_id: str, metadata: dict[str, str]) -> None:
    db.add(LocalGateAuditEvent(
        organization_id=student.organization_id,
        branch_id=student.branch_id,
        actor_type="local_admin",
        actor_id=actor_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        metadata_json=metadata,
    ))


def _commit(db: Session) -> None:
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise


def grant_consent(db: Session, student_id: int, purpose: str,
                  policy_version: str, source: str, actor_id: str):
    _require_local_sqlite(db)
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    row = BiometricConsent(student_id=student.id, purpose=purpose, action="granted",
                           policy_version=policy_version, source=source)
    try:
        db.add(row)
        db.flush()
        _audit(db, student, actor_id, "biometric.consent.granted",
               "biometric_consent", str(row.id),
               {"purpose": purpose, "policy_version": policy_version, "source": source})
        _commit(db)
        db.refresh(row)
        return row
    except Exception:
        db.rollback()
        raise


def withdraw_consent(db: Session, student_id: int, purpose: str,
                     policy_version: str, source: str, actor_id: str):
    _require_local_sqlite(db)
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    current = _latest_consent(db, student_id, purpose)
    if current is None:
        raise HTTPException(status_code=409, detail="No consent history exists for this purpose.")
    if current.action == "withdrawn":
        return {"consent_id": current.id, "action": "withdrawn",
                "deleted_embeddings": 0, "already_withdrawn": True}

    withdrawn = BiometricConsent(student_id=student.id, purpose=purpose, action="withdrawn",
                                 policy_version=policy_version, source=source)
    try:
        db.add(withdrawn)
        db.flush()
        embeddings = db.scalars(
            select(FaceEmbedding).where(FaceEmbedding.student_id == student.id)
        ).all()
        for embedding in embeddings:
            _audit(db, student, actor_id, "biometric.embedding.deleted",
                   "face_embedding", str(embedding.id),
                   {"reason": "consent_withdrawn", "purpose": purpose})
            db.delete(embedding)
        _audit(db, student, actor_id, "biometric.consent.withdrawn",
               "biometric_consent", str(withdrawn.id),
               {"purpose": purpose, "deleted_embeddings": str(len(embeddings))})
        _commit(db)
        return {"consent_id": withdrawn.id, "action": "withdrawn",
                "deleted_embeddings": len(embeddings), "already_withdrawn": False}
    except Exception:
        db.rollback()
        raise


def create_embedding(db: Session, student_id: int, purpose: str,
                     model_name: str, model_version: str, embedding_data: bytes,
                     embedding_dimension: int, is_normalized: bool, actor_id: str):
    _require_local_sqlite(db)
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    consent = _latest_consent(db, student_id, purpose)
    if consent is None or consent.action != "granted":
        raise HTTPException(status_code=409, detail="Active biometric consent is required.")
    row = FaceEmbedding(
        student_id=student.id, consent_id=consent.id,
        model_name=model_name, model_version=model_version,
        embedding_data=embedding_data, embedding_dimension=embedding_dimension,
        embedding_dtype="float32", is_normalized=is_normalized, is_active=True,
    )
    try:
        db.add(row)
        db.flush()
        _audit(db, student, actor_id, "biometric.embedding.created",
               "face_embedding", str(row.id),
               {"purpose": purpose, "model_name": model_name,
                "model_version": model_version, "dimension": str(embedding_dimension)})
        _commit(db)
        db.refresh(row)
        return {"id": row.id, "student_id": row.student_id, "consent_id": row.consent_id,
                "model_name": row.model_name, "model_version": row.model_version,
                "embedding_dimension": row.embedding_dimension,
                "is_normalized": row.is_normalized, "is_active": row.is_active,
                "created_at": row.created_at.isoformat() if row.created_at else None}
    except Exception:
        db.rollback()
        raise


def _consent_response(row):
    if row is None:
        return {"action": "not_recorded"}
    return {"id": row.id, "student_id": row.student_id, "purpose": row.purpose,
            "action": row.action, "policy_version": row.policy_version,
            "source": row.source,
            "recorded_at": row.recorded_at.isoformat() if row.recorded_at else None}


class ConsentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    purpose: str = Field(min_length=1, max_length=50)
    policy_version: str = Field(min_length=1, max_length=40)
    source: str = Field(min_length=1, max_length=50)


class EmbeddingInput(ConsentInput):
    model_name: str = Field(min_length=1, max_length=100)
    model_version: str = Field(min_length=1, max_length=80)
    embedding_data_base64: str = Field(min_length=4, max_length=2_000_000)
    embedding_dimension: int = Field(gt=0, le=16384)
    is_normalized: bool = True


@router.get("/students/{student_id}/biometric-consent")
def read_consent(student_id: int, purpose: str = Query(min_length=1, max_length=50),
                 _: str = Depends(require_local_admin), db: Session = Depends(_session)):
    _require_local_sqlite(db)
    if db.get(Student, student_id) is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    return _consent_response(_latest_consent(db, student_id, purpose))


@router.post("/students/{student_id}/biometric-consent", status_code=201)
def grant_consent_endpoint(student_id: int, payload: ConsentInput,
                           actor_id: str = Depends(require_local_admin),
                           db: Session = Depends(_session)):
    row = grant_consent(db, student_id, payload.purpose, payload.policy_version,
                        payload.source, actor_id)
    return _consent_response(row)


@router.post("/students/{student_id}/biometric-consent/withdraw")
def withdraw_consent_endpoint(student_id: int, payload: ConsentInput,
                               actor_id: str = Depends(require_local_admin),
                               db: Session = Depends(_session)):
    return withdraw_consent(db, student_id, payload.purpose, payload.policy_version,
                            payload.source, actor_id)


@router.post("/students/{student_id}/face-embeddings", status_code=201)
def create_embedding_endpoint(student_id: int, payload: EmbeddingInput,
                              actor_id: str = Depends(require_local_admin),
                              db: Session = Depends(_session)):
    try:
        data = base64.b64decode(payload.embedding_data_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=422,
                            detail="embedding_data_base64 must be valid Base64.") from exc
    if not data:
        raise HTTPException(status_code=422, detail="Embedding data cannot be empty.")
    return create_embedding(
        db, student_id, payload.purpose, payload.model_name, payload.model_version,
        data, payload.embedding_dimension, payload.is_normalized, actor_id,
    )
