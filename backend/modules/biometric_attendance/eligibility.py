from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select

from backend.models.biometric_consent import BiometricConsent
from backend.models.face_embedding import FaceEmbedding
from backend.models.student import Student
from backend.models.academic import StudentTermEnrollment
from backend.models.courses import (
    CourseOffering,
    LectureSession,
    LectureSessionOffering,
    StudentCourseEnrollment,
)
from .contracts import EligibleFaceTemplate


BIOMETRIC_PURPOSE = "face_recognition"


@dataclass(frozen=True, slots=True)
class EligibleLectureContext:
    lecture_session: LectureSession
    templates: tuple[EligibleFaceTemplate, ...]


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def load_eligible_face_templates(
    db,
    *,
    organization_id: int,
    branch_id: int,
    lecture_session_id: int,
    now: datetime | None = None,
) -> EligibleLectureContext:
    """Return templates only for active students enrolled in this actual lecture.

    The current consent is determined by latest recorded_at + id, so a later
    withdrawal or expiry invalidates every previously stored face template.
    """

    current_time = _as_utc(now or datetime.now(timezone.utc))
    lecture = db.scalar(
        select(LectureSession).where(
            LectureSession.id == lecture_session_id,
            LectureSession.organization_id == organization_id,
            LectureSession.branch_id == branch_id,
        )
    )
    if lecture is None:
        raise HTTPException(status_code=404, detail="جلسة المحاضرة غير موجودة في نطاق المؤسسة والفرع.")
    if lecture.status != "scheduled":
        raise HTTPException(status_code=409, detail="جلسة المحاضرة ليست في حالة مجدولة.")
    if current_time > _as_utc(lecture.ends_at):
        raise HTTPException(status_code=409, detail="انتهت المحاضرة ولا يمكن تسجيل حضور جديد.")

    latest_consent_id = (
        select(BiometricConsent.id)
        .where(
            BiometricConsent.student_id == Student.id,
            BiometricConsent.purpose == BIOMETRIC_PURPOSE,
        )
        .order_by(BiometricConsent.recorded_at.desc(), BiometricConsent.id.desc())
        .limit(1)
        .correlate(Student)
        .scalar_subquery()
    )

    statement = (
        select(
            StudentTermEnrollment,
            Student,
            FaceEmbedding,
            BiometricConsent,
        )
        .select_from(StudentTermEnrollment)
        .join(
            Student,
            (Student.id == StudentTermEnrollment.student_id)
            & (Student.organization_id == StudentTermEnrollment.organization_id)
            & (Student.branch_id == StudentTermEnrollment.branch_id),
        )
        .join(
            StudentCourseEnrollment,
            (StudentCourseEnrollment.student_term_enrollment_id == StudentTermEnrollment.id)
            & (StudentCourseEnrollment.organization_id == StudentTermEnrollment.organization_id)
            & (StudentCourseEnrollment.branch_id == StudentTermEnrollment.branch_id)
            & (StudentCourseEnrollment.academic_term_id == StudentTermEnrollment.academic_term_id)
            & (StudentCourseEnrollment.academic_group_id == StudentTermEnrollment.academic_group_id),
        )
        .join(
            LectureSessionOffering,
            (LectureSessionOffering.course_offering_id == StudentCourseEnrollment.course_offering_id)
            & (LectureSessionOffering.organization_id == StudentCourseEnrollment.organization_id)
            & (LectureSessionOffering.branch_id == StudentCourseEnrollment.branch_id)
            & (LectureSessionOffering.academic_term_id == StudentCourseEnrollment.academic_term_id),
        )
        .join(
            CourseOffering,
            (CourseOffering.id == LectureSessionOffering.course_offering_id)
            & (CourseOffering.organization_id == LectureSessionOffering.organization_id)
            & (CourseOffering.branch_id == LectureSessionOffering.branch_id)
            & (CourseOffering.academic_term_id == LectureSessionOffering.academic_term_id),
        )
        .join(
            FaceEmbedding,
            (FaceEmbedding.student_id == Student.id)
            & (FaceEmbedding.is_active.is_(True)),
        )
        .join(
            BiometricConsent,
            (BiometricConsent.id == FaceEmbedding.consent_id)
            & (BiometricConsent.student_id == Student.id),
        )
        .where(
            StudentTermEnrollment.organization_id == organization_id,
            StudentTermEnrollment.branch_id == branch_id,
            StudentTermEnrollment.academic_term_id == lecture.academic_term_id,
            StudentTermEnrollment.status == "enrolled",
            Student.status == "active",
            StudentCourseEnrollment.status == "enrolled",
            CourseOffering.status == "active",
            LectureSessionOffering.lecture_session_id == lecture.id,
            FaceEmbedding.embedding_dimension == 512,
            FaceEmbedding.embedding_dtype == "float32",
            FaceEmbedding.is_normalized.is_(True),
            BiometricConsent.id == latest_consent_id,
            BiometricConsent.purpose == BIOMETRIC_PURPOSE,
            BiometricConsent.action == "granted",
            BiometricConsent.student_confirmed.is_(True),
        )
        .distinct()
    )

    rows = db.execute(statement).all()
    templates = tuple(
        EligibleFaceTemplate(
            student_id=student.id,
            student_term_enrollment_id=enrollment.id,
            face_embedding_id=embedding.id,
            consent_id=consent.id,
            model_name=embedding.model_name,
            model_version=embedding.model_version,
            embedding_data=bytes(embedding.embedding_data),
            embedding_dimension=embedding.embedding_dimension,
            embedding_dtype=embedding.embedding_dtype,
        )
        for enrollment, student, embedding, consent in rows
    )
    return EligibleLectureContext(lecture_session=lecture, templates=templates)


def candidate_is_still_eligible(
    db,
    *,
    organization_id: int,
    branch_id: int,
    lecture_session_id: int,
    face_embedding_id: int,
    consent_id: int,
    now: datetime | None = None,
) -> bool:
    """Recheck current consent and academic eligibility immediately before write."""

    context = load_eligible_face_templates(
        db,
        organization_id=organization_id,
        branch_id=branch_id,
        lecture_session_id=lecture_session_id,
        now=now,
    )
    return any(
        item.face_embedding_id == face_embedding_id
        and item.consent_id == consent_id
        for item in context.templates
    )
