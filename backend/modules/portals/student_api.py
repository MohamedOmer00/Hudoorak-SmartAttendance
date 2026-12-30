from __future__ import annotations

from sqlalchemy import and_, select
from fastapi import APIRouter, Depends, HTTPException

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
from backend.modules.attendance.api import (
    AttendanceAdminPrincipal, _require_admin_permission,
)


router = APIRouter(prefix="/api/v1/student-portal", tags=["Student Portal"])
_profile_permission = _require_admin_permission("student.profile.read")
_attendance_permission = _require_admin_permission("student.attendance.read")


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
