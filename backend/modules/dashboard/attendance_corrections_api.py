from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.models.academic import StudentTermEnrollment
from backend.models.courses import LectureAttendance, LectureSession
from backend.models.lecture_attendance_correction import (
    LectureAttendanceCorrectionEvent,
    LectureAttendanceCorrectionRequest,
)
from backend.models.student import Student
from backend.modules.attendance.api import AttendanceAdminPrincipal, _require_admin_permission


router = APIRouter(
    prefix="/api/v1/admin/attendance-corrections",
    tags=["Administration - Lecture Attendance Corrections"],
)
_review_permission = _require_admin_permission("academic.attendance.corrections.review")


class AttendanceCorrectionDecisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    review_reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_rejection_reason(self):
        if self.decision == "reject" and len((self.review_reason or "").strip()) < 3:
            raise ValueError("سبب رفض طلب التصحيح مطلوب ويجب ألا يقل عن ثلاثة أحرف.")
        if self.review_reason is not None and len(self.review_reason.strip()) < 3:
            raise ValueError("ملاحظة المراجعة يجب ألا تقل عن ثلاثة أحرف.")
        return self


def _event_data(event: LectureAttendanceCorrectionEvent) -> dict:
    return {
        "event_id": event.event_id,
        "action": event.action,
        "actor_type": event.actor_type,
        "actor_id": event.actor_id,
        "attendance_status_before": event.attendance_status_before,
        "attendance_status_after": event.attendance_status_after,
        "reason": event.reason,
        "occurred_at": event.occurred_at.isoformat() if event.occurred_at else None,
    }


@router.get("")
def list_attendance_correction_requests(
    status: str = "pending",
    actor: AttendanceAdminPrincipal = Depends(_review_permission),
):
    if status not in {"pending", "approved", "rejected", "all"}:
        raise HTTPException(status_code=422, detail="مرشح حالة الطلب غير صالح.")

    with SessionLocal() as db:
        statement = (
            select(LectureAttendanceCorrectionRequest, Student, LectureSession)
            .join(
                StudentTermEnrollment,
                and_(
                    StudentTermEnrollment.id
                    == LectureAttendanceCorrectionRequest.student_term_enrollment_id,
                    StudentTermEnrollment.organization_id
                    == LectureAttendanceCorrectionRequest.organization_id,
                    StudentTermEnrollment.branch_id
                    == LectureAttendanceCorrectionRequest.branch_id,
                    StudentTermEnrollment.academic_term_id
                    == LectureAttendanceCorrectionRequest.academic_term_id,
                ),
            )
            .join(
                Student,
                and_(
                    Student.id == StudentTermEnrollment.student_id,
                    Student.organization_id == StudentTermEnrollment.organization_id,
                    Student.branch_id == StudentTermEnrollment.branch_id,
                ),
            )
            .join(
                LectureSession,
                and_(
                    LectureSession.id == LectureAttendanceCorrectionRequest.lecture_session_id,
                    LectureSession.organization_id
                    == LectureAttendanceCorrectionRequest.organization_id,
                    LectureSession.branch_id == LectureAttendanceCorrectionRequest.branch_id,
                    LectureSession.academic_term_id
                    == LectureAttendanceCorrectionRequest.academic_term_id,
                ),
            )
            .where(
                LectureAttendanceCorrectionRequest.organization_id == actor.organization_id,
                LectureAttendanceCorrectionRequest.branch_id == actor.branch_id,
            )
        )
        if status != "all":
            statement = statement.where(LectureAttendanceCorrectionRequest.status == status)
        rows = db.execute(
            statement.order_by(
                LectureAttendanceCorrectionRequest.created_at.desc(),
                LectureAttendanceCorrectionRequest.request_id.desc(),
            ).limit(300)
        ).all()
        if not rows:
            return {"items": []}

        request_ids = [request.request_id for request, _, _ in rows]
        events = db.scalars(
            select(LectureAttendanceCorrectionEvent).where(
                LectureAttendanceCorrectionEvent.organization_id == actor.organization_id,
                LectureAttendanceCorrectionEvent.branch_id == actor.branch_id,
                LectureAttendanceCorrectionEvent.request_id.in_(request_ids),
            ).order_by(
                LectureAttendanceCorrectionEvent.occurred_at,
                LectureAttendanceCorrectionEvent.event_id,
            )
        ).all()
        events_by_request: dict[int, list[dict]] = {}
        for event in events:
            events_by_request.setdefault(event.request_id, []).append(_event_data(event))

        return {
            "items": [{
                "request_id": request.request_id,
                "lecture_session_id": lecture.id,
                "lecture_title": lecture.title,
                "lecture_status": lecture.status,
                "student_id": student.id,
                "student_code": student.student_code,
                "student_name": student.full_name,
                "previous_status": request.previous_status,
                "requested_status": request.requested_status,
                "reason": request.reason,
                "status": request.status,
                "requested_by": request.requested_by,
                "created_at": request.created_at.isoformat() if request.created_at else None,
                "reviewed_by": request.reviewed_by,
                "reviewed_at": request.reviewed_at.isoformat() if request.reviewed_at else None,
                "review_reason": request.review_reason,
                "events": events_by_request.get(request.request_id, []),
            } for request, student, lecture in rows],
        }


@router.post("/{request_id}/decision")
def decide_attendance_correction_request(
    request_id: int,
    payload: AttendanceCorrectionDecisionInput,
    actor: AttendanceAdminPrincipal = Depends(_review_permission),
):
    now = datetime.now(timezone.utc)
    review_reason = payload.review_reason.strip() if payload.review_reason else None
    try:
        with SessionLocal.begin() as db:
            request_row = db.scalar(
                select(LectureAttendanceCorrectionRequest)
                .where(
                    LectureAttendanceCorrectionRequest.request_id == request_id,
                    LectureAttendanceCorrectionRequest.organization_id == actor.organization_id,
                    LectureAttendanceCorrectionRequest.branch_id == actor.branch_id,
                )
                .with_for_update()
            )
            if request_row is None:
                raise HTTPException(status_code=404, detail="طلب التصحيح غير موجود في الفرع الحالي.")
            if request_row.status != "pending":
                raise HTTPException(status_code=409, detail="تمت مراجعة هذا الطلب مسبقاً.")

            lecture = db.scalar(select(LectureSession).where(
                LectureSession.id == request_row.lecture_session_id,
                LectureSession.organization_id == actor.organization_id,
                LectureSession.branch_id == actor.branch_id,
                LectureSession.academic_term_id == request_row.academic_term_id,
            ))
            if lecture is None or lecture.status != "completed" or lecture.closed_at is None:
                raise HTTPException(
                    status_code=409,
                    detail="لم تعد المحاضرة في حالة مكتملة؛ لا يمكن اعتماد التصحيح.",
                )

            attendance = db.scalar(select(LectureAttendance).where(
                LectureAttendance.organization_id == actor.organization_id,
                LectureAttendance.branch_id == actor.branch_id,
                LectureAttendance.academic_term_id == request_row.academic_term_id,
                LectureAttendance.lecture_session_id == request_row.lecture_session_id,
                LectureAttendance.student_term_enrollment_id
                == request_row.student_term_enrollment_id,
            ))
            current_status = attendance.status if attendance is not None else "absent"
            current_attendance_id = attendance.id if attendance is not None else None

            if payload.decision == "approve" and (
                current_status != request_row.previous_status
                or current_attendance_id != request_row.original_attendance_id
            ):
                raise HTTPException(
                    status_code=409,
                    detail="تغير سجل الحضور بعد تقديم الطلب؛ راجع الحالة الحالية قبل اتخاذ قرار جديد.",
                )

            new_request_status = "approved" if payload.decision == "approve" else "rejected"
            result = db.execute(
                update(LectureAttendanceCorrectionRequest)
                .where(
                    LectureAttendanceCorrectionRequest.request_id == request_row.request_id,
                    LectureAttendanceCorrectionRequest.organization_id == actor.organization_id,
                    LectureAttendanceCorrectionRequest.branch_id == actor.branch_id,
                    LectureAttendanceCorrectionRequest.status == "pending",
                )
                .values(
                    status=new_request_status,
                    reviewed_by=str(actor.user_id),
                    reviewed_at=now,
                    review_reason=review_reason,
                )
            )
            if result.rowcount != 1:
                raise HTTPException(status_code=409, detail="اتخذ مسؤول آخر قراراً في هذا الطلب بالتزامن.")

            final_attendance_status = current_status
            if payload.decision == "approve":
                final_attendance_status = request_row.requested_status
                if attendance is None:
                    db.add(LectureAttendance(
                        organization_id=actor.organization_id,
                        branch_id=actor.branch_id,
                        academic_term_id=request_row.academic_term_id,
                        lecture_session_id=request_row.lecture_session_id,
                        student_term_enrollment_id=request_row.student_term_enrollment_id,
                        status=request_row.requested_status,
                        source="manual",
                        marked_at=now,
                        recorded_by=str(actor.user_id),
                        reason=request_row.reason,
                    ))
                else:
                    attendance.status = request_row.requested_status

            db.add(LectureAttendanceCorrectionEvent(
                request_id=request_row.request_id,
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                actor_type="admin",
                actor_id=str(actor.user_id),
                action=new_request_status,
                attendance_status_before=current_status,
                attendance_status_after=final_attendance_status,
                reason=review_reason or request_row.reason,
                occurred_at=now,
            ))
            db.flush()
            return {
                "request_id": request_row.request_id,
                "status": new_request_status,
                "attendance_status": final_attendance_status,
                "message": (
                    "تم اعتماد طلب التصحيح وتحديث سجل الحضور."
                    if payload.decision == "approve"
                    else "تم رفض طلب التصحيح مع الإبقاء على سجل الحضور كما هو."
                ),
            }
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail="تعذر تطبيق القرار بسبب تعارض في سجل الحضور؛ لم يتم اعتماد أي تغيير جزئي.",
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="تعذر حفظ قرار مراجعة طلب التصحيح.") from exc
