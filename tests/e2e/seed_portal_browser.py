from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import select

from backend.database import SessionLocal
from backend.models.academic import (
    AcademicGroup,
    AcademicTerm,
    AcademicYear,
    Department,
    Faculty,
    Specialization,
    StudyLevel,
    StudentTermEnrollment,
)
from backend.models.branch import Branch
from backend.models.courses import (
    Course,
    CourseOffering,
    CourseOfferingGroup,
    LectureSession,
    LectureSessionOffering,
    StudentCourseEnrollment,
)
from backend.models.employee import Employee
from backend.models.membership import Membership
from backend.models.membership_role import MembershipRole
from backend.models.organization import Organization
from backend.models.permission import Permission
from backend.models.role import Role
from backend.models.role_permission import RolePermission
from backend.models.room import Room
from backend.models.student import Student
from backend.modules.accounts.application.account_service import create_account


DATABASE_URL = os.environ.get("DATABASE_URL", "")
EXPECTED_DATABASE_PREFIX = "sqlite:////tmp/hudoorak-portal-browser-e2e"

STUDENT_EMAIL = "portal.student.browser@example.invalid"
STUDENT_PASSWORD = "Student-E2E-Password-2026!"
FACULTY_EMAIL = "portal.faculty.browser@example.invalid"
FACULTY_PASSWORD = "Faculty-E2E-Password-2026!"
REVIEWER_EMAIL = "portal.correction.reviewer@example.invalid"
REVIEWER_PASSWORD = "Correction-Reviewer-E2E-2026!"

OUTPUT_PATH = Path(
    os.environ.get(
        "HUDOORAK_E2E_SEED_OUTPUT",
        "/tmp/hudoorak-portal-browser-seed.json",
    )
)


def ensure_test_database() -> None:
    if not DATABASE_URL.startswith(EXPECTED_DATABASE_PREFIX):
        raise RuntimeError(
            "Refusing to seed: DATABASE_URL must point to the dedicated "
            "temporary Hudoorak browser E2E SQLite database."
        )


def load_fixed_role(db, code: str, expected_permissions: set[str]) -> Role:
    role = db.scalar(
        select(Role).where(
            Role.code == code,
            Role.organization_id.is_(None),
            Role.is_system.is_(True),
            Role.is_active.is_(True),
        )
    )
    if role is None:
        raise RuntimeError(f"Required system role '{code}' was not seeded by migrations.")

    actual_permissions = set(
        db.scalars(
            select(Permission.code)
            .select_from(RolePermission)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(RolePermission.role_id == role.id)
        ).all()
    )
    if actual_permissions != expected_permissions:
        raise RuntimeError(
            f"System role '{code}' permission contract mismatch: "
            f"expected {sorted(expected_permissions)}, got {sorted(actual_permissions)}"
        )
    return role


def attach_role(db, *, user, organization, branch, role) -> None:
    membership = Membership(
        user_id=user.id,
        organization_id=organization.id,
        status="active",
        joined_at=datetime.now(timezone.utc),
    )
    db.add(membership)
    db.flush()

    db.add(
        MembershipRole(
            membership_id=membership.id,
            organization_id=organization.id,
            role_id=role.id,
            branch_id=branch.id,
            granted_by=user.id,
        )
    )
    db.flush()


def main() -> None:
    ensure_test_database()

    student_role_permissions = {
        "student.profile.read",
        "student.attendance.read",
        "student.attendance.corrections.request",
    }
    faculty_role_permissions = {
        "faculty.lectures.read",
        "faculty.lecture_sessions.open",
        "faculty.lecture_sessions.close",
        "faculty.attendance.read",
        "faculty.attendance.manual",
    }

    now = datetime.now(timezone.utc).replace(microsecond=0)

    with SessionLocal.begin() as db:
        student_role = load_fixed_role(db, "student", student_role_permissions)
        faculty_role = load_fixed_role(db, "faculty", faculty_role_permissions)

        organization = Organization(
            name="مؤسسة اختبار حضورك",
            code="PORTAL-E2E-ORG",
            status="active",
        )
        db.add(organization)
        db.flush()

        branch = Branch(
            organization_id=organization.id,
            name="فرع اختبار البوابة",
            code="PORTAL-E2E-BRANCH",
            status="active",
        )
        db.add(branch)
        db.flush()

        student_user = create_account(
            db,
            email=STUDENT_EMAIL,
            password=STUDENT_PASSWORD,
        )
        faculty_user = create_account(
            db,
            email=FACULTY_EMAIL,
            password=FACULTY_PASSWORD,
        )
        reviewer_user = create_account(
            db,
            email=REVIEWER_EMAIL,
            password=REVIEWER_PASSWORD,
        )

        correction_review_permission = db.scalar(
            select(Permission).where(
                Permission.code == "academic.attendance.corrections.review"
            )
        )
        if correction_review_permission is None:
            raise RuntimeError("Correction reviewer permission was not seeded by migrations.")
        reviewer_role = Role(
            organization_id=organization.id,
            code="portal_correction_reviewer",
            name="Portal Correction Reviewer",
            description="Synthetic browser-test reviewer role only.",
            is_system=False,
            is_active=True,
        )
        db.add(reviewer_role)
        db.flush()
        db.add(RolePermission(
            role_id=reviewer_role.id,
            permission_id=correction_review_permission.id,
        ))
        db.flush()

        attach_role(
            db,
            user=student_user,
            organization=organization,
            branch=branch,
            role=student_role,
        )
        attach_role(
            db,
            user=faculty_user,
            organization=organization,
            branch=branch,
            role=faculty_role,
        )
        attach_role(
            db,
            user=reviewer_user,
            organization=organization,
            branch=branch,
            role=reviewer_role,
        )

        student = Student(
            organization_id=organization.id,
            branch_id=branch.id,
            student_code="PORTAL-E2E-ST-001",
            full_name="طالب اختبار البوابة",
            status="active",
            user_id=student_user.id,
        )
        employee = Employee(
            organization_id=organization.id,
            branch_id=branch.id,
            employee_code="PORTAL-E2E-EMP-001",
            full_name="دكتورة اختبار البوابة",
            status="active",
            user_id=faculty_user.id,
        )
        other_employee = Employee(
            organization_id=organization.id,
            branch_id=branch.id,
            employee_code="PORTAL-E2E-EMP-002",
            full_name="عضو هيئة تدريس آخر",
            status="active",
        )
        db.add_all([student, employee, other_employee])
        db.flush()

        academic_faculty = Faculty(
            organization_id=organization.id,
            code="PORTAL-E2E-FAC",
            name="كلية اختبار البوابة",
            status="active",
        )
        db.add(academic_faculty)
        db.flush()

        department = Department(
            organization_id=organization.id,
            faculty_id=academic_faculty.id,
            code="PORTAL-E2E-DEPT",
            name="قسم تقنية المعلومات للاختبار",
            status="active",
        )
        db.add(department)
        db.flush()

        specialization = Specialization(
            organization_id=organization.id,
            department_id=department.id,
            code="PORTAL-E2E-IT",
            name="تقنية المعلومات - اختبار",
            status="active",
        )
        db.add(specialization)
        db.flush()

        level = StudyLevel(
            organization_id=organization.id,
            specialization_id=specialization.id,
            code="PORTAL-E2E-LEVEL-1",
            name="المستوى الأول - اختبار",
            sequence_no=1,
            status="active",
        )
        year = AcademicYear(
            organization_id=organization.id,
            code="2026-2027-E2E",
            name="السنة الأكاديمية 2026-2027 - اختبار",
            starts_on=date(2026, 9, 1),
            ends_on=date(2027, 6, 30),
            status="active",
        )
        db.add_all([level, year])
        db.flush()

        term = AcademicTerm(
            organization_id=organization.id,
            academic_year_id=year.id,
            code="PORTAL-E2E-TERM-1",
            name="السمستر الأول - اختبار",
            starts_on=date(2026, 9, 1),
            ends_on=date(2027, 1, 31),
            status="active",
        )
        db.add(term)
        db.flush()

        group = AcademicGroup(
            organization_id=organization.id,
            branch_id=branch.id,
            academic_year_id=year.id,
            specialization_id=specialization.id,
            study_level_id=level.id,
            code="PORTAL-E2E-GROUP-1",
            name="المجموعة الأولى - اختبار",
            status="active",
        )
        db.add(group)
        db.flush()

        term_enrollment = StudentTermEnrollment(
            organization_id=organization.id,
            branch_id=branch.id,
            student_id=student.id,
            academic_term_id=term.id,
            academic_group_id=group.id,
            status="enrolled",
        )
        db.add(term_enrollment)
        db.flush()

        course = Course(
            organization_id=organization.id,
            department_id=department.id,
            code="PORTAL-E2E-101",
            name="مبادئ الشبكات - اختبار البوابة",
            status="active",
        )
        db.add(course)
        db.flush()

        offering = CourseOffering(
            organization_id=organization.id,
            branch_id=branch.id,
            academic_term_id=term.id,
            course_id=course.id,
            specialization_id=specialization.id,
            study_level_id=level.id,
            status="active",
        )
        db.add(offering)
        db.flush()

        db.add(
            CourseOfferingGroup(
                organization_id=organization.id,
                branch_id=branch.id,
                academic_term_id=term.id,
                course_offering_id=offering.id,
                academic_group_id=group.id,
            )
        )
        db.add(
            StudentCourseEnrollment(
                organization_id=organization.id,
                branch_id=branch.id,
                academic_term_id=term.id,
                student_term_enrollment_id=term_enrollment.id,
                course_offering_id=offering.id,
                academic_group_id=group.id,
                status="enrolled",
            )
        )

        room = Room(
            organization_id=organization.id,
            branch_id=branch.id,
            code="PORTAL-E2E-ROOM-01",
            name="قاعة اختبار البوابة",
            capacity=40,
            status="active",
        )
        db.add(room)
        db.flush()

        assigned_lecture = LectureSession(
            organization_id=organization.id,
            branch_id=branch.id,
            academic_term_id=term.id,
            title="محاضرة الشبكات - اختبار البوابة",
            starts_at=now - timedelta(minutes=2),
            ends_at=now + timedelta(minutes=55),
            instructor_employee_id=employee.id,
            room_id=room.id,
            status="scheduled",
        )
        private_lecture = LectureSession(
            organization_id=organization.id,
            branch_id=branch.id,
            academic_term_id=term.id,
            title="محاضرة خاصة بعضو آخر - لا يجب أن تظهر",
            starts_at=now + timedelta(hours=1),
            ends_at=now + timedelta(hours=2),
            instructor_employee_id=other_employee.id,
            room_id=room.id,
            status="scheduled",
        )
        db.add_all([assigned_lecture, private_lecture])
        db.flush()

        db.add(
            LectureSessionOffering(
                organization_id=organization.id,
                branch_id=branch.id,
                academic_term_id=term.id,
                lecture_session_id=assigned_lecture.id,
                course_offering_id=offering.id,
            )
        )
        result = {
            "organization_id": organization.id,
            "branch_id": branch.id,
            "student_email": STUDENT_EMAIL,
            "student_password": STUDENT_PASSWORD,
            "faculty_email": FACULTY_EMAIL,
            "faculty_password": FACULTY_PASSWORD,
            "reviewer_email": REVIEWER_EMAIL,
            "reviewer_password": REVIEWER_PASSWORD,
            "lecture_session_id": assigned_lecture.id,
            "student_name": student.full_name,
            "student_code": student.student_code,
            "specialization_name": specialization.name,
            "study_level_name": level.name,
            "lecture_title": assigned_lecture.title,
            "private_lecture_title": private_lecture.title,
        }

    OUTPUT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        "Seeded isolated portal browser fixture: "
        f"organization_id={result['organization_id']}, "
        f"branch_id={result['branch_id']}, "
        f"student_code={result['student_code']}."
    )


if __name__ == "__main__":
    main()
