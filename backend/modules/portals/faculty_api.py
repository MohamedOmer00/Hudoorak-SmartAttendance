from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, select, update

from backend.database import SessionLocal
from backend.models.academic import AcademicTerm, StudentTermEnrollment
from backend.models.courses import (
    Course, CourseOffering, LectureAttendance, LectureSession,
    LectureSessionOffering, StudentCourseEnrollment,
)
from backend.models.employee import Employee
from backend.models.room import Room
from backend.models.student import Student
from backend.modules.attendance.api import (
    AttendanceAdminPrincipal, _require_admin_permission,
)


router = APIRouter(prefix="/api/v1/faculty-portal", tags=["Faculty Portal"])
_lectures_permission = _require_admin_permission("faculty.lectures.read")
_open_permission = _require_admin_permission("faculty.lecture_sessions.open")
_close_permission = _require_admin_permission("faculty.lecture_sessions.close")
_attendance_permission = _require_admin_permission("faculty.attendance.read")


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _employee_in_scope(db, actor: AttendanceAdminPrincipal) -> Employee:
    try:
        user_id = int(actor.user_id)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="هوية الحساب غير صالحة.") from exc

    employee = db.scalar(select(Employee).where(
        Employee.user_id == user_id,
        Employee.organization_id == actor.organization_id,
        Employee.branch_id == actor.branch_id,
        Employee.status == "active",
    ))
    if employee is None:
        raise HTTPException(
            status_code=404,
            detail="لا يوجد ملف وظيفي نشط مرتبط بهذا الحساب في الفرع المحدد.",
        )
    return employee


def _assigned_session(db, session_id: int, actor: AttendanceAdminPrincipal, employee: Employee) -> LectureSession:
    lecture = db.scalar(select(LectureSession).where(
        LectureSession.id == session_id,
        LectureSession.organization_id == actor.organization_id,
        LectureSession.branch_id == actor.branch_id,
        LectureSession.instructor_employee_id == employee.id,
    ))
    if lecture is None:
        raise HTTPException(
            status_code=404,
            detail="جلسة المحاضرة غير موجودة ضمن المحاضرات المسندة إليك.",
        )
    return lecture


def _lecture_payload(db, lecture: LectureSession) -> dict:
    term = db.get(AcademicTerm, lecture.academic_term_id)
    room = (
        db.scalar(select(Room).where(
            Room.id == lecture.room_id,
            Room.organization_id == lecture.organization_id,
            Room.branch_id == lecture.branch_id,
        ))
        if lecture.room_id is not None else None
    )
    courses = db.execute(
        select(Course.code, Course.name)
        .select_from(LectureSessionOffering)
        .join(CourseOffering, and_(
            CourseOffering.id == LectureSessionOffering.course_offering_id,
            CourseOffering.organization_id == LectureSessionOffering.organization_id,
            CourseOffering.branch_id == LectureSessionOffering.branch_id,
            CourseOffering.academic_term_id == LectureSessionOffering.academic_term_id,
        ))
        .join(Course, and_(
            Course.id == CourseOffering.course_id,
            Course.organization_id == CourseOffering.organization_id,
        ))
        .where(
            LectureSessionOffering.organization_id == lecture.organization_id,
            LectureSessionOffering.branch_id == lecture.branch_id,
            LectureSessionOffering.lecture_session_id == lecture.id,
        )
        .order_by(Course.code)
    ).all()

    return {
        "id": lecture.id,
        "title": lecture.title,
        "status": lecture.status,
        "starts_at": lecture.starts_at.isoformat(),
        "ends_at": lecture.ends_at.isoformat(),
        "opened_at": lecture.opened_at.isoformat() if lecture.opened_at else None,
        "closed_at": lecture.closed_at.isoformat() if lecture.closed_at else None,
        "academic_term": (
            {"id": term.id, "code": term.code, "name": term.name, "status": term.status}
            if term is not None else None
        ),
        "room": {"id": room.id, "code": room.code, "name": room.name} if room else None,
        "courses": [{"code": code, "name": name} for code, name in courses],
    }


@router.get("/lectures")
def list_my_lecture_sessions(actor: AttendanceAdminPrincipal = Depends(_lectures_permission)):
    with SessionLocal() as db:
        employee = _employee_in_scope(db, actor)
        lectures = db.scalars(
            select(LectureSession).where(
                LectureSession.organization_id == actor.organization_id,
                LectureSession.branch_id == actor.branch_id,
                LectureSession.instructor_employee_id == employee.id,
            ).order_by(LectureSession.starts_at.desc(), LectureSession.id.desc()).limit(500)
        ).all()
        return {
            "employee": {
                "id": employee.id,
                "employee_code": employee.employee_code,
                "full_name": employee.full_name,
            },
            "items": [_lecture_payload(db, lecture) for lecture in lectures],
        }


@router.get("/lectures/{session_id}")
def read_my_lecture_session(
    session_id: int,
    actor: AttendanceAdminPrincipal = Depends(_lectures_permission),
):
    with SessionLocal() as db:
        employee = _employee_in_scope(db, actor)
        lecture = _assigned_session(db, session_id, actor, employee)
        return {"lecture": _lecture_payload(db, lecture)}


@router.post("/lectures/{session_id}/open")
def open_my_lecture_session(
    session_id: int,
    actor: AttendanceAdminPrincipal = Depends(_open_permission),
):
    now = _now_utc()
    with SessionLocal.begin() as db:
        employee = _employee_in_scope(db, actor)
        lecture = _assigned_session(db, session_id, actor, employee)
        if lecture.status != "scheduled":
            raise HTTPException(status_code=409, detail="لا يمكن فتح جلسة غير مجدولة أو مكتملة أو ملغاة.")
        if lecture.opened_at is not None or lecture.closed_at is not None:
            raise HTTPException(status_code=409, detail="سبق فتح هذه الجلسة أو إغلاقها.")
        starts_at = _as_utc(lecture.starts_at)
        ends_at = _as_utc(lecture.ends_at)
        if now < starts_at - timedelta(minutes=30):
            raise HTTPException(status_code=409, detail="يمكن فتح الجلسة قبل موعدها بثلاثين دقيقة فقط.")
        if now >= ends_at:
            raise HTTPException(status_code=409, detail="انتهى موعد الجلسة ولا يمكن فتحها الآن.")

        result = db.execute(update(LectureSession).where(
            LectureSession.id == lecture.id,
            LectureSession.organization_id == actor.organization_id,
            LectureSession.branch_id == actor.branch_id,
            LectureSession.instructor_employee_id == employee.id,
            LectureSession.status == "scheduled",
            LectureSession.opened_at.is_(None),
            LectureSession.closed_at.is_(None),
        ).values(opened_at=now))
        if result.rowcount != 1:
            raise HTTPException(status_code=409, detail="تغيرت حالة الجلسة بالتزامن؛ أعد تحميل بياناتها.")
        db.refresh(lecture)
        return {"message": "تم فتح جلسة المحاضرة.", "lecture": _lecture_payload(db, lecture)}


@router.post("/lectures/{session_id}/close")
def close_my_lecture_session(
    session_id: int,
    actor: AttendanceAdminPrincipal = Depends(_close_permission),
):
    now = _now_utc()
    with SessionLocal.begin() as db:
        employee = _employee_in_scope(db, actor)
        lecture = _assigned_session(db, session_id, actor, employee)
        if lecture.status != "scheduled":
            raise HTTPException(status_code=409, detail="الجلسة ليست مفتوحة أو سبق إغلاقها.")
        if lecture.opened_at is None or lecture.closed_at is not None:
            raise HTTPException(status_code=409, detail="يجب فتح الجلسة قبل إغلاقها.")
        if now < _as_utc(lecture.starts_at):
            raise HTTPException(status_code=409, detail="لا يمكن إغلاق الجلسة قبل موعد بدايتها.")

        result = db.execute(update(LectureSession).where(
            LectureSession.id == lecture.id,
            LectureSession.organization_id == actor.organization_id,
            LectureSession.branch_id == actor.branch_id,
            LectureSession.instructor_employee_id == employee.id,
            LectureSession.status == "scheduled",
            LectureSession.opened_at.is_not(None),
            LectureSession.closed_at.is_(None),
        ).values(closed_at=now, status="completed"))
        if result.rowcount != 1:
            raise HTTPException(status_code=409, detail="تغيرت حالة الجلسة بالتزامن؛ أعد تحميل بياناتها.")
        db.refresh(lecture)
        return {"message": "تم إغلاق الجلسة واعتماد حالتها كمكتملة.", "lecture": _lecture_payload(db, lecture)}


@router.get("/lectures/{session_id}/attendance")
def read_my_lecture_attendance(
    session_id: int,
    actor: AttendanceAdminPrincipal = Depends(_attendance_permission),
):
    with SessionLocal() as db:
        employee = _employee_in_scope(db, actor)
        lecture = _assigned_session(db, session_id, actor, employee)
        statement = (
            select(StudentTermEnrollment, Student, LectureAttendance)
            .select_from(LectureSessionOffering)
            .join(StudentCourseEnrollment, and_(
                StudentCourseEnrollment.course_offering_id == LectureSessionOffering.course_offering_id,
                StudentCourseEnrollment.organization_id == LectureSessionOffering.organization_id,
                StudentCourseEnrollment.branch_id == LectureSessionOffering.branch_id,
                StudentCourseEnrollment.academic_term_id == LectureSessionOffering.academic_term_id,
            ))
            .join(StudentTermEnrollment, and_(
                StudentTermEnrollment.id == StudentCourseEnrollment.student_term_enrollment_id,
                StudentTermEnrollment.organization_id == StudentCourseEnrollment.organization_id,
                StudentTermEnrollment.branch_id == StudentCourseEnrollment.branch_id,
                StudentTermEnrollment.academic_term_id == StudentCourseEnrollment.academic_term_id,
            ))
            .join(Student, and_(
                Student.id == StudentTermEnrollment.student_id,
                Student.organization_id == StudentTermEnrollment.organization_id,
                Student.branch_id == StudentTermEnrollment.branch_id,
            ))
            .outerjoin(LectureAttendance, and_(
                LectureAttendance.organization_id == StudentTermEnrollment.organization_id,
                LectureAttendance.branch_id == StudentTermEnrollment.branch_id,
                LectureAttendance.academic_term_id == StudentTermEnrollment.academic_term_id,
                LectureAttendance.lecture_session_id == lecture.id,
                LectureAttendance.student_term_enrollment_id == StudentTermEnrollment.id,
            ))
            .where(
                LectureSessionOffering.organization_id == actor.organization_id,
                LectureSessionOffering.branch_id == actor.branch_id,
                LectureSessionOffering.lecture_session_id == lecture.id,
                StudentCourseEnrollment.status.in_(("enrolled", "completed")),
                StudentTermEnrollment.status.in_(("enrolled", "completed")),
                Student.status == "active",
            )
            .order_by(Student.full_name, Student.student_code)
            .distinct()
        )
        rows = db.execute(statement).unique().all()
        items = []
        for enrollment, student, attendance in rows:
            status = (
                attendance.status
                if attendance is not None
                else (
                    "absent"
                    if lecture.status == "completed" or lecture.closed_at is not None
                    else "pending"
                )
            )
            items.append({
                "student_id": student.id,
                "student_code": student.student_code,
                "student_name": student.full_name,
                "student_term_enrollment_id": enrollment.id,
                "attendance_status": status,
                "source": attendance.source if attendance is not None else None,
                "marked_at": (
                    attendance.marked_at.isoformat()
                    if attendance is not None and attendance.marked_at is not None
                    else None
                ),
            })

        return {
            "lecture_session_id": lecture.id,
            "session_status": lecture.status,
            "items": items,
            "summary": {
                "total": len(items),
                "present": sum(x["attendance_status"] == "present" for x in items),
                "late": sum(x["attendance_status"] == "late" for x in items),
                "excused": sum(x["attendance_status"] == "excused" for x in items),
                "absent": sum(x["attendance_status"] == "absent" for x in items),
                "pending": sum(x["attendance_status"] == "pending" for x in items),
            },
        }
