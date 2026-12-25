from __future__ import annotations
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from backend.database import SessionLocal
from backend.models.academic import StudentTermEnrollment
from backend.models.courses import LectureAttendance, LectureSession, LectureSessionOffering, StudentCourseEnrollment
from backend.models.employee import Employee
from backend.models.room import Room
from backend.models.student import Student
from backend.modules.attendance.api import AttendanceAdminPrincipal, _require_admin_permission

router = APIRouter(prefix="/api/v1/admin/schedule", tags=["Administration - Timetable and Lecture Attendance"])
_schedule_admin = _require_admin_permission("academic.schedule.manage")
_lecture_attendance_admin = _require_admin_permission("academic.lecture_attendance.manual")

class EmployeeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee_code: str = Field(min_length=1, max_length=64)
    full_name: str = Field(min_length=2, max_length=200)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=30)

class RoomCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=160)
    capacity: int | None = Field(default=None, ge=1)

class ManualAttendanceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_term_enrollment_id: int = Field(gt=0)
    reason: str | None = Field(default=None, max_length=500)

def _session_in_scope(db, session_id: int, actor: AttendanceAdminPrincipal) -> LectureSession:
    row = db.scalar(select(LectureSession).where(
        LectureSession.id == session_id, LectureSession.organization_id == actor.organization_id,
        LectureSession.branch_id == actor.branch_id,
    ))
    if row is None:
        raise HTTPException(404, "جلسة المحاضرة غير موجودة في الفرع الحالي.")
    return row

@router.get("/employees")
def list_employees(actor: AttendanceAdminPrincipal = Depends(_schedule_admin)):
    with SessionLocal() as db:
        rows = db.scalars(select(Employee).where(Employee.organization_id == actor.organization_id, Employee.branch_id == actor.branch_id).order_by(Employee.full_name)).all()
        return {"items": [{"id": x.id, "employee_code": x.employee_code, "full_name": x.full_name, "email": x.email, "phone": x.phone, "status": x.status} for x in rows]}

@router.post("/employees", status_code=201)
def create_employee(payload: EmployeeCreate, actor: AttendanceAdminPrincipal = Depends(_schedule_admin)):
    try:
        with SessionLocal.begin() as db:
            row = Employee(organization_id=actor.organization_id, branch_id=actor.branch_id,
                employee_code=payload.employee_code.strip(), full_name=payload.full_name.strip(),
                email=payload.email.strip().lower() if payload.email else None,
                phone=payload.phone.strip() if payload.phone else None, status="active")
            db.add(row); db.flush()
            return {"id": row.id, "employee_code": row.employee_code, "full_name": row.full_name, "status": row.status}
    except IntegrityError as exc:
        raise HTTPException(409, "رقم الموظف مستخدم مسبقًا في هذا الفرع.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر حفظ سجل الموظف.") from exc

@router.get("/rooms")
def list_rooms(actor: AttendanceAdminPrincipal = Depends(_schedule_admin)):
    with SessionLocal() as db:
        rows = db.scalars(select(Room).where(Room.organization_id == actor.organization_id, Room.branch_id == actor.branch_id).order_by(Room.code)).all()
        return {"items": [{"id": x.id, "code": x.code, "name": x.name, "capacity": x.capacity, "status": x.status} for x in rows]}

@router.post("/rooms", status_code=201)
def create_room(payload: RoomCreate, actor: AttendanceAdminPrincipal = Depends(_schedule_admin)):
    try:
        with SessionLocal.begin() as db:
            row = Room(organization_id=actor.organization_id, branch_id=actor.branch_id,
                code=payload.code.strip(), name=payload.name.strip(), capacity=payload.capacity, status="active")
            db.add(row); db.flush()
            return {"id": row.id, "code": row.code, "name": row.name, "capacity": row.capacity, "status": row.status}
    except IntegrityError as exc:
        raise HTTPException(409, "رمز القاعة مستخدم مسبقًا في هذا الفرع.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر حفظ القاعة.") from exc

@router.post("/sessions/{session_id}/attendance", status_code=201)
def mark_manual_lecture_attendance(session_id: int, payload: ManualAttendanceInput, actor: AttendanceAdminPrincipal = Depends(_lecture_attendance_admin)):
    try:
        with SessionLocal.begin() as db:
            session = _session_in_scope(db, session_id, actor)
            if session.status != "scheduled":
                raise HTTPException(409, "لا يمكن تسجيل الحضور لمحاضرة غير مجدولة أو ملغاة.")
            now = datetime.now(timezone.utc)
            starts_at = session.starts_at if session.starts_at.tzinfo else session.starts_at.replace(tzinfo=timezone.utc)
            ends_at = session.ends_at if session.ends_at.tzinfo else session.ends_at.replace(tzinfo=timezone.utc)
            if now > ends_at:
                raise HTTPException(409, "انتهت المحاضرة؛ لا يمكن تسجيل حضور جديد من هذه الواجهة.")
            enrollment = db.scalar(select(StudentTermEnrollment).where(
                StudentTermEnrollment.id == payload.student_term_enrollment_id,
                StudentTermEnrollment.organization_id == actor.organization_id,
                StudentTermEnrollment.branch_id == actor.branch_id,
                StudentTermEnrollment.academic_term_id == session.academic_term_id,
                StudentTermEnrollment.status == "enrolled"))
            if enrollment is None:
                raise HTTPException(422, "التسجيل الفصلي للطالب غير نشط أو لا يتبع هذه المحاضرة.")
            student = db.scalar(select(Student).where(
                Student.id == enrollment.student_id, Student.organization_id == actor.organization_id,
                Student.branch_id == actor.branch_id, Student.status == "active"))
            if student is None:
                raise HTTPException(409, "سجل الطالب غير نشط أو غير متاح في الفرع الحالي.")
            eligible = db.scalar(select(StudentCourseEnrollment.id).join(
                LectureSessionOffering,
                (LectureSessionOffering.course_offering_id == StudentCourseEnrollment.course_offering_id)
                & (LectureSessionOffering.organization_id == StudentCourseEnrollment.organization_id)
                & (LectureSessionOffering.branch_id == StudentCourseEnrollment.branch_id)
                & (LectureSessionOffering.academic_term_id == StudentCourseEnrollment.academic_term_id)
            ).where(
                LectureSessionOffering.organization_id == actor.organization_id,
                LectureSessionOffering.branch_id == actor.branch_id,
                LectureSessionOffering.lecture_session_id == session.id,
                StudentCourseEnrollment.organization_id == actor.organization_id,
                StudentCourseEnrollment.branch_id == actor.branch_id,
                StudentCourseEnrollment.academic_term_id == session.academic_term_id,
                StudentCourseEnrollment.student_term_enrollment_id == enrollment.id,
                StudentCourseEnrollment.academic_group_id == enrollment.academic_group_id,
                StudentCourseEnrollment.status == "enrolled").limit(1))
            if eligible is None:
                raise HTTPException(403, "الطالب غير مسجل في أي طرح مقرر مرتبط بهذه الجلسة.")
            already = db.scalar(select(LectureAttendance.id).where(
                LectureAttendance.organization_id == actor.organization_id,
                LectureAttendance.branch_id == actor.branch_id,
                LectureAttendance.lecture_session_id == session.id,
                LectureAttendance.student_term_enrollment_id == enrollment.id))
            if already is not None:
                raise HTTPException(409, "تم تسجيل حضور هذا الطالب لهذه الجلسة الفعلية مسبقًا.")
            status = "present" if now <= starts_at + timedelta(minutes=30) else "late"
            row = LectureAttendance(organization_id=actor.organization_id, branch_id=actor.branch_id,
                academic_term_id=session.academic_term_id, lecture_session_id=session.id,
                student_term_enrollment_id=enrollment.id, status=status, source="manual",
                marked_at=now, recorded_by=actor.user_id, reason=payload.reason)
            db.add(row); db.flush()
            return {"id": row.id, "lecture_session_id": session.id, "student_term_enrollment_id": enrollment.id,
                "student_code": student.student_code, "student_name": student.full_name, "status": status,
                "source": "manual", "marked_at": now.isoformat(),
                "message": "تم تسجيل الحضور مرة واحدة للجلسة الفعلية، بصرف النظر عن عدد المقررات المرتبطة بها."}
    except IntegrityError as exc:
        raise HTTPException(409, "سبق تسجيل حضور الطالب لهذه الجلسة؛ يمنع النظام التكرار.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر حفظ سجل حضور المحاضرة.") from exc

@router.get("/sessions/{session_id}/attendance")
def list_lecture_attendance(session_id: int, actor: AttendanceAdminPrincipal = Depends(_lecture_attendance_admin)):
    with SessionLocal() as db:
        session = _session_in_scope(db, session_id, actor)
        rows = db.execute(select(LectureAttendance, StudentTermEnrollment, Student).join(
            StudentTermEnrollment,
            (StudentTermEnrollment.id == LectureAttendance.student_term_enrollment_id)
            & (StudentTermEnrollment.organization_id == LectureAttendance.organization_id)
            & (StudentTermEnrollment.branch_id == LectureAttendance.branch_id)
            & (StudentTermEnrollment.academic_term_id == LectureAttendance.academic_term_id)
        ).join(Student,
            (Student.id == StudentTermEnrollment.student_id)
            & (Student.organization_id == StudentTermEnrollment.organization_id)
            & (Student.branch_id == StudentTermEnrollment.branch_id)
        ).where(LectureAttendance.organization_id == actor.organization_id,
            LectureAttendance.branch_id == actor.branch_id,
            LectureAttendance.lecture_session_id == session.id).order_by(LectureAttendance.marked_at)).all()
        return {"items": [{"id": a.id, "student_id": s.id, "student_code": s.student_code,
            "student_name": s.full_name, "student_term_enrollment_id": e.id,
            "academic_group_id": e.academic_group_id, "status": a.status, "source": a.source,
            "marked_at": a.marked_at.isoformat(), "recorded_by": a.recorded_by, "reason": a.reason,
            "biometric_provenance": {
                "consent_id": a.biometric_consent_id,
                "face_embedding_id_snapshot": a.face_embedding_id,
                "capture_device_id": a.capture_device_id,
                "pad_decision": a.pad_decision,
                "pad_provider": a.pad_provider,
                "pad_model_version": a.pad_model_version,
                "recognition_provider": a.recognition_provider,
                "recognition_model_version": a.recognition_model_version,
                "face_similarity": a.face_similarity,
            } if a.source == "face" else None}
            for a, e, s in rows]}
