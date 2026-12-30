from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError

from backend.database import SessionLocal
from backend.models.academic import (
    AcademicGroup, AcademicTerm, AcademicYear, Specialization, StudyLevel,
    StudentTermEnrollment,
)
from backend.models.branch import Branch
from backend.models.courses import (
    LectureAttendance, LectureSession, LectureSessionOffering,
    StudentCourseEnrollment,
)
from backend.models.organization import Organization
from backend.models.student import Student
from backend.models.lecture_attendance_correction import (
    LectureAttendanceCorrectionEvent,
    LectureAttendanceCorrectionRequest,
)
from backend.modules.attendance.api import (
    AttendanceAdminPrincipal, _require_admin_permission,
)


router = APIRouter(prefix="/api/v1/student-portal", tags=["Student Portal"])
_profile_permission = _require_admin_permission("student.profile.read")
_attendance_permission = _require_admin_permission("student.attendance.read")
_correction_request_permission = _require_admin_permission("student.attendance.corrections.request")


class AttendanceCorrectionRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requested_status: Literal["present", "late", "excused"]
    reason: str = Field(min_length=3, max_length=500)


def _student_in_scope(db, actor: AttendanceAdminPrincipal) -> Student:
    try:
        user_id = int(actor.user_id)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="هوية الحساب غير صالحة.") from exc

    student = db.scalar(select(Student).where(
        Student.user_id == user_id,
        Student.organization_id == actor.organization_id,
        Student.branch_id == actor.branch_id,
    ))
    if student is None:
        raise HTTPException(
            status_code=404,
            detail="لا يوجد ملف طالب مرتبط بهذا الحساب في المؤسسة والفرع المحددين.",
        )
    return student


@router.get("/profile")
def read_own_student_profile(
    actor: AttendanceAdminPrincipal = Depends(_profile_permission),
):
    with SessionLocal() as db:
        student = _student_in_scope(db, actor)
        organization = db.get(Organization, actor.organization_id)
        branch = db.get(Branch, actor.branch_id)
        return {
            "student": {
                "id": student.id,
                "student_code": student.student_code,
                "full_name": student.full_name,
                "status": student.status,
            },
            "organization": {
                "id": organization.id,
                "name": organization.name,
                "code": organization.code,
            },
            "branch": {
                "id": branch.id,
                "name": branch.name,
                "code": branch.code,
            },
        }


@router.get("/enrollments")
def read_own_term_enrollments(
    actor: AttendanceAdminPrincipal = Depends(_profile_permission),
):
    with SessionLocal() as db:
        student = _student_in_scope(db, actor)
        statement = (
            select(
                StudentTermEnrollment, AcademicTerm, AcademicYear,
                AcademicGroup, Specialization, StudyLevel,
            )
            .join(AcademicTerm, and_(
                AcademicTerm.id == StudentTermEnrollment.academic_term_id,
                AcademicTerm.organization_id == StudentTermEnrollment.organization_id,
            ))
            .join(AcademicYear, and_(
                AcademicYear.id == AcademicTerm.academic_year_id,
                AcademicYear.organization_id == AcademicTerm.organization_id,
            ))
            .join(AcademicGroup, and_(
                AcademicGroup.id == StudentTermEnrollment.academic_group_id,
                AcademicGroup.organization_id == StudentTermEnrollment.organization_id,
                AcademicGroup.branch_id == StudentTermEnrollment.branch_id,
            ))
            .join(Specialization, and_(
                Specialization.id == AcademicGroup.specialization_id,
                Specialization.organization_id == AcademicGroup.organization_id,
            ))
            .join(StudyLevel, and_(
                StudyLevel.id == AcademicGroup.study_level_id,
                StudyLevel.organization_id == AcademicGroup.organization_id,
                StudyLevel.specialization_id == AcademicGroup.specialization_id,
            ))
            .where(
                StudentTermEnrollment.student_id == student.id,
                StudentTermEnrollment.organization_id == actor.organization_id,
                StudentTermEnrollment.branch_id == actor.branch_id,
            )
            .order_by(AcademicYear.starts_on.desc(), AcademicTerm.starts_on.desc())
        )
        rows = db.execute(statement).all()
        return {
            "student_id": student.id,
            "items": [
                {
                    "id": enrollment.id,
                    "status": enrollment.status,
                    "academic_term": {
                        "id": term.id,
                        "code": term.code,
                        "name": term.name,
                        "starts_on": term.starts_on.isoformat(),
                        "ends_on": term.ends_on.isoformat(),
                        "status": term.status,
                    },
                    "academic_year": {
                        "id": year.id,
                        "code": year.code,
                        "name": year.name,
                        "status": year.status,
                    },
                    "academic_group": {
                        "id": group.id,
                        "code": group.code,
                        "name": group.name,
                    },
                    "specialization": {
                        "id": specialization.id,
                        "code": specialization.code,
                        "name": specialization.name,
                    },
                    "study_level": {
                        "id": level.id,
                        "code": level.code,
                        "name": level.name,
                        "sequence_no": level.sequence_no,
                    },
                    "is_current": term.status == "active" and year.status == "active",
                }
                for enrollment, term, year, group, specialization, level in rows
            ],
        }


@router.get("/attendance")
def read_own_lecture_attendance(
    actor: AttendanceAdminPrincipal = Depends(_attendance_permission),
):
    with SessionLocal() as db:
        student = _student_in_scope(db, actor)
        statement = (
            select(LectureSession, LectureAttendance)
            .select_from(StudentTermEnrollment)
            .join(StudentCourseEnrollment, and_(
                StudentCourseEnrollment.student_term_enrollment_id == StudentTermEnrollment.id,
                StudentCourseEnrollment.organization_id == StudentTermEnrollment.organization_id,
                StudentCourseEnrollment.branch_id == StudentTermEnrollment.branch_id,
                StudentCourseEnrollment.academic_term_id == StudentTermEnrollment.academic_term_id,
            ))
            .join(LectureSessionOffering, and_(
                LectureSessionOffering.course_offering_id == StudentCourseEnrollment.course_offering_id,
                LectureSessionOffering.organization_id == StudentCourseEnrollment.organization_id,
                LectureSessionOffering.branch_id == StudentCourseEnrollment.branch_id,
                LectureSessionOffering.academic_term_id == StudentCourseEnrollment.academic_term_id,
            ))
            .join(LectureSession, and_(
                LectureSession.id == LectureSessionOffering.lecture_session_id,
                LectureSession.organization_id == LectureSessionOffering.organization_id,
                LectureSession.branch_id == LectureSessionOffering.branch_id,
                LectureSession.academic_term_id == LectureSessionOffering.academic_term_id,
            ))
            .outerjoin(LectureAttendance, and_(
                LectureAttendance.organization_id == StudentTermEnrollment.organization_id,
                LectureAttendance.branch_id == StudentTermEnrollment.branch_id,
                LectureAttendance.academic_term_id == StudentTermEnrollment.academic_term_id,
                LectureAttendance.lecture_session_id == LectureSession.id,
                LectureAttendance.student_term_enrollment_id == StudentTermEnrollment.id,
            ))
            .where(
                StudentTermEnrollment.student_id == student.id,
                StudentTermEnrollment.organization_id == actor.organization_id,
                StudentTermEnrollment.branch_id == actor.branch_id,
                StudentTermEnrollment.status.in_(("enrolled", "completed")),
                StudentCourseEnrollment.status.in_(("enrolled", "completed")),
                LectureSession.status != "cancelled",
            )
            .order_by(LectureSession.starts_at.desc())
            .distinct()
        )
        rows = db.execute(statement).unique().all()

        items = []
        summary = {
            "present": 0, "late": 0, "excused": 0, "absent": 0, "pending": 0,
        }
        for lecture, attendance in rows:
            status = (
                attendance.status
                if attendance is not None
                else (
                    "absent"
                    if lecture.status == "completed" or lecture.closed_at is not None
                    else "pending"
                )
            )
            summary[status] = summary.get(status, 0) + 1
            items.append({
                "lecture_session_id": lecture.id,
                "title": lecture.title,
                "starts_at": lecture.starts_at.isoformat(),
                "ends_at": lecture.ends_at.isoformat(),
                "session_status": lecture.status,
                "attendance_status": status,
                "source": attendance.source if attendance is not None else None,
                "marked_at": (
                    attendance.marked_at.isoformat()
                    if attendance is not None and attendance.marked_at is not None
                    else None
                ),
            })

        return {"student_id": student.id, "summary": summary, "items": items}



@router.get("/attendance/correction-requests")
def list_own_attendance_correction_requests(
    actor: AttendanceAdminPrincipal = Depends(_attendance_permission),
):
    with SessionLocal() as db:
        student = _student_in_scope(db, actor)
        requests = db.scalars(
            select(LectureAttendanceCorrectionRequest).where(
                LectureAttendanceCorrectionRequest.organization_id == actor.organization_id,
                LectureAttendanceCorrectionRequest.branch_id == actor.branch_id,
                LectureAttendanceCorrectionRequest.student_term_enrollment_id.in_(
                    select(StudentTermEnrollment.id).where(
                        StudentTermEnrollment.student_id == student.id,
                        StudentTermEnrollment.organization_id == actor.organization_id,
                        StudentTermEnrollment.branch_id == actor.branch_id,
                    )
                ),
            ).order_by(
                LectureAttendanceCorrectionRequest.created_at.desc(),
                LectureAttendanceCorrectionRequest.request_id.desc(),
            )
        ).all()
        if not requests:
            return {"student_id": student.id, "items": []}

        request_ids = [item.request_id for item in requests]
        events = db.scalars(
            select(LectureAttendanceCorrectionEvent).where(
                LectureAttendanceCorrectionEvent.request_id.in_(request_ids),
                LectureAttendanceCorrectionEvent.organization_id == actor.organization_id,
                LectureAttendanceCorrectionEvent.branch_id == actor.branch_id,
            ).order_by(
                LectureAttendanceCorrectionEvent.occurred_at,
                LectureAttendanceCorrectionEvent.event_id,
            )
        ).all()
        events_by_request: dict[int, list[dict]] = {}
        for event in events:
            events_by_request.setdefault(event.request_id, []).append({
                "action": event.action,
                "actor_type": event.actor_type,
                "actor_id": event.actor_id,
                "attendance_status_before": event.attendance_status_before,
                "attendance_status_after": event.attendance_status_after,
                "reason": event.reason,
                "occurred_at": event.occurred_at.isoformat() if event.occurred_at else None,
            })

        lectures = {
            row.id: row
            for row in db.scalars(select(LectureSession).where(
                LectureSession.organization_id == actor.organization_id,
                LectureSession.branch_id == actor.branch_id,
                LectureSession.id.in_({item.lecture_session_id for item in requests}),
            )).all()
        }
        return {
            "student_id": student.id,
            "items": [{
                "request_id": item.request_id,
                "lecture_session_id": item.lecture_session_id,
                "lecture_title": lectures[item.lecture_session_id].title
                    if item.lecture_session_id in lectures else "محاضرة غير متاحة",
                "previous_status": item.previous_status,
                "requested_status": item.requested_status,
                "reason": item.reason,
                "status": item.status,
                "review_reason": item.review_reason,
                "created_at": item.created_at.isoformat() if item.created_at else None,
                "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None,
                "events": events_by_request.get(item.request_id, []),
            } for item in requests],
        }


@router.post("/attendance/{session_id}/correction-requests", status_code=201)
def create_own_attendance_correction_request(
    session_id: int,
    payload: AttendanceCorrectionRequestInput,
    actor: AttendanceAdminPrincipal = Depends(_correction_request_permission),
):
    reason = payload.reason.strip()
    if len(reason) < 3:
        raise HTTPException(status_code=422, detail="سبب طلب التصحيح مطلوب ويجب ألا يقل عن ثلاثة أحرف.")

    try:
        with SessionLocal.begin() as db:
            student = _student_in_scope(db, actor)
            lecture = db.scalar(select(LectureSession).where(
                LectureSession.id == session_id,
                LectureSession.organization_id == actor.organization_id,
                LectureSession.branch_id == actor.branch_id,
            ))
            if lecture is None:
                raise HTTPException(status_code=404, detail="المحاضرة غير موجودة في الفرع الحالي.")
            if lecture.status != "completed" or lecture.closed_at is None:
                raise HTTPException(
                    status_code=409,
                    detail="لا يمكن طلب تصحيح الحضور قبل إغلاق المحاضرة واعتمادها كمكتملة.",
                )

            enrollment = db.scalar(
                select(StudentTermEnrollment)
                .join(StudentCourseEnrollment, and_(
                    StudentCourseEnrollment.student_term_enrollment_id == StudentTermEnrollment.id,
                    StudentCourseEnrollment.organization_id == StudentTermEnrollment.organization_id,
                    StudentCourseEnrollment.branch_id == StudentTermEnrollment.branch_id,
                    StudentCourseEnrollment.academic_term_id == StudentTermEnrollment.academic_term_id,
                    StudentCourseEnrollment.academic_group_id == StudentTermEnrollment.academic_group_id,
                ))
                .join(LectureSessionOffering, and_(
                    LectureSessionOffering.course_offering_id == StudentCourseEnrollment.course_offering_id,
                    LectureSessionOffering.organization_id == StudentCourseEnrollment.organization_id,
                    LectureSessionOffering.branch_id == StudentCourseEnrollment.branch_id,
                    LectureSessionOffering.academic_term_id == StudentCourseEnrollment.academic_term_id,
                ))
                .where(
                    StudentTermEnrollment.student_id == student.id,
                    StudentTermEnrollment.organization_id == actor.organization_id,
                    StudentTermEnrollment.branch_id == actor.branch_id,
                    StudentTermEnrollment.academic_term_id == lecture.academic_term_id,
                    StudentTermEnrollment.status.in_(("enrolled", "completed")),
                    StudentCourseEnrollment.status.in_(("enrolled", "completed")),
                    LectureSessionOffering.lecture_session_id == lecture.id,
                    LectureSessionOffering.organization_id == actor.organization_id,
                    LectureSessionOffering.branch_id == actor.branch_id,
                    LectureSessionOffering.academic_term_id == lecture.academic_term_id,
                )
                .distinct()
                .limit(1)
            )
            if enrollment is None:
                raise HTTPException(
                    status_code=404,
                    detail="لا يوجد تسجيل أكاديمي نشط لك مرتبط بهذه المحاضرة.",
                )

            attendance = db.scalar(select(LectureAttendance).where(
                LectureAttendance.organization_id == actor.organization_id,
                LectureAttendance.branch_id == actor.branch_id,
                LectureAttendance.lecture_session_id == lecture.id,
                LectureAttendance.student_term_enrollment_id == enrollment.id,
            ))
            previous_status = attendance.status if attendance is not None else "absent"
            if payload.requested_status == previous_status:
                raise HTTPException(
                    status_code=422,
                    detail="الحالة المطلوبة مطابقة للحالة المسجلة حالياً؛ اختر حالة مختلفة.",
                )

            pending = db.scalar(select(LectureAttendanceCorrectionRequest.request_id).where(
                LectureAttendanceCorrectionRequest.organization_id == actor.organization_id,
                LectureAttendanceCorrectionRequest.branch_id == actor.branch_id,
                LectureAttendanceCorrectionRequest.lecture_session_id == lecture.id,
                LectureAttendanceCorrectionRequest.student_term_enrollment_id == enrollment.id,
                LectureAttendanceCorrectionRequest.status == "pending",
            ))
            if pending is not None:
                raise HTTPException(
                    status_code=409,
                    detail="يوجد طلب تصحيح قيد المراجعة لهذه المحاضرة بالفعل.",
                )

            correction = LectureAttendanceCorrectionRequest(
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                academic_term_id=lecture.academic_term_id,
                lecture_session_id=lecture.id,
                student_term_enrollment_id=enrollment.id,
                original_attendance_id=attendance.id if attendance is not None else None,
                previous_status=previous_status,
                requested_status=payload.requested_status,
                reason=reason,
                requested_by=str(actor.user_id),
                status="pending",
            )
            db.add(correction)
            db.flush()
            db.add(LectureAttendanceCorrectionEvent(
                request_id=correction.request_id,
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                actor_type="student",
                actor_id=str(actor.user_id),
                action="requested",
                attendance_status_before=previous_status,
                attendance_status_after=previous_status,
                reason=reason,
            ))
            db.flush()
            return {
                "request_id": correction.request_id,
                "lecture_session_id": lecture.id,
                "lecture_title": lecture.title,
                "previous_status": previous_status,
                "requested_status": correction.requested_status,
                "reason": correction.reason,
                "status": correction.status,
                "message": "تم تقديم طلب التصحيح وإرساله إلى المسؤول المختص للمراجعة.",
            }
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail="يوجد طلب تصحيح قيد المراجعة لهذه المحاضرة بالفعل.",
        ) from exc
