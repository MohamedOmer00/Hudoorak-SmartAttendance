from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base
from backend.models.academic import (
    AcademicGroup, AcademicTerm, AcademicYear, Department, Faculty,
    Specialization, StudyLevel, StudentTermEnrollment,
)
from backend.models.biometric_consent import BiometricConsent
from backend.models.branch import Branch
from backend.models.courses import (
    Course, CourseOffering, CourseOfferingGroup, LectureAttendance,
    LectureSession, LectureSessionOffering, StudentCourseEnrollment,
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
from backend.models.user_session import UserSession
from backend.models.user import User
from backend.models.lecture_attendance_correction import (
    LectureAttendanceCorrectionEvent,
    LectureAttendanceCorrectionRequest,
)
from backend.modules.accounts.application.session_service import create_session
from backend.modules.attendance import attendance_auth
from backend.modules.attendance.attendance_auth import resolve_attendance_admin_principal
from backend.modules.portals import faculty_api, student_api
from backend.modules.portals.faculty_api import router as faculty_router
from backend.modules.portals.student_api import router as student_router
from backend.modules.dashboard import attendance_corrections_api
from backend.modules.dashboard.attendance_corrections_api import router as attendance_corrections_router


STUDENT_PERMISSIONS = {
    "student.profile.read",
    "student.attendance.read",
    "student.attendance.corrections.request",
}
CORRECTION_REVIEW_PERMISSIONS = {"academic.attendance.corrections.review"}
FACULTY_PERMISSIONS = {
    "faculty.lectures.read",
    "faculty.lecture_sessions.open",
    "faculty.lecture_sessions.close",
    "faculty.attendance.read",
    "faculty.attendance.manual",
}


class PortalApiIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(self.engine, "connect")
        def enable_foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")

        tables = [
            Organization.__table__,
            Branch.__table__,
            User.__table__,
            Membership.__table__,
            Role.__table__,
            Permission.__table__,
            RolePermission.__table__,
            MembershipRole.__table__,
            UserSession.__table__,
            Student.__table__,
            Employee.__table__,
            Faculty.__table__,
            Department.__table__,
            Specialization.__table__,
            AcademicYear.__table__,
            AcademicTerm.__table__,
            StudyLevel.__table__,
            AcademicGroup.__table__,
            StudentTermEnrollment.__table__,
            Course.__table__,
            CourseOffering.__table__,
            CourseOfferingGroup.__table__,
            StudentCourseEnrollment.__table__,
            Room.__table__,
            LectureSession.__table__,
            LectureSessionOffering.__table__,
            BiometricConsent.__table__,
            LectureAttendance.__table__,
            LectureAttendanceCorrectionRequest.__table__,
            LectureAttendanceCorrectionEvent.__table__,
        ]
        Base.metadata.create_all(self.engine, tables=tables)
        self.factory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
        )

        now = datetime.now(timezone.utc).replace(microsecond=0)
        with self.factory.begin() as db:
            organization = Organization(
                name="Portal Test Institution",
                code="PORTAL-TEST",
                status="active",
            )
            db.add(organization)
            db.flush()

            branch = Branch(
                organization_id=organization.id,
                name="Portal Test Branch",
                code="PORTAL-BRANCH",
                status="active",
            )
            branch_two = Branch(
                organization_id=organization.id,
                name="Other Branch",
                code="PORTAL-BRANCH-2",
                status="active",
            )
            db.add_all([branch, branch_two])
            db.flush()

            admin_user = User(
                email="portal.test.admin@example.invalid",
                password_hash="test-only-hash",
                is_active=True,
            )
            student_one_user = User(
                email="portal.student.one@example.invalid",
                password_hash="test-only-hash",
                is_active=True,
            )
            student_two_user = User(
                email="portal.student.two@example.invalid",
                password_hash="test-only-hash",
                is_active=True,
            )
            faculty_one_user = User(
                email="portal.faculty.one@example.invalid",
                password_hash="test-only-hash",
                is_active=True,
            )
            faculty_two_user = User(
                email="portal.faculty.two@example.invalid",
                password_hash="test-only-hash",
                is_active=True,
            )
            reviewer_user = User(
                email="portal.corrections.reviewer@example.invalid",
                password_hash="test-only-hash",
                is_active=True,
            )
            db.add_all([
                admin_user, student_one_user, student_two_user,
                faculty_one_user, faculty_two_user, reviewer_user,
            ])
            db.flush()

            permissions = {
                code: Permission(
                    code=code,
                    name=code,
                    description="Synthetic portal API integration permission.",
                )
                for code in STUDENT_PERMISSIONS | FACULTY_PERMISSIONS | CORRECTION_REVIEW_PERMISSIONS
            }
            db.add_all(permissions.values())
            db.flush()

            student_role = Role(
                organization_id=None,
                code="student",
                name="Student",
                description="Least privilege test role.",
                is_system=True,
                is_active=True,
            )
            faculty_role = Role(
                organization_id=None,
                code="faculty",
                name="Faculty",
                description="Least privilege test role.",
                is_system=True,
                is_active=True,
            )
            correction_reviewer_role = Role(
                organization_id=organization.id,
                code="correction_reviewer_test",
                name="Correction Reviewer Test",
                description="Isolated test-only attendance correction reviewer.",
                is_system=False,
                is_active=True,
            )
            db.add_all([student_role, faculty_role, correction_reviewer_role])
            db.flush()

            db.add_all([
                *[
                    RolePermission(
                        role_id=student_role.id,
                        permission_id=permissions[code].id,
                    )
                    for code in STUDENT_PERMISSIONS
                ],
                *[
                    RolePermission(
                        role_id=faculty_role.id,
                        permission_id=permissions[code].id,
                    )
                    for code in FACULTY_PERMISSIONS
                ],
                RolePermission(
                    role_id=correction_reviewer_role.id,
                    permission_id=permissions["academic.attendance.corrections.review"].id,
                ),
            ])
            db.flush()

            def attach_role(user: User, role: Role) -> None:
                membership = Membership(
                    user_id=user.id,
                    organization_id=organization.id,
                    status="active",
                )
                db.add(membership)
                db.flush()
                db.add(MembershipRole(
                    membership_id=membership.id,
                    organization_id=organization.id,
                    role_id=role.id,
                    branch_id=branch.id,
                    granted_by=admin_user.id,
                ))

            attach_role(student_one_user, student_role)
            attach_role(student_two_user, student_role)
            attach_role(faculty_one_user, faculty_role)
            attach_role(faculty_two_user, faculty_role)
            attach_role(reviewer_user, correction_reviewer_role)
            db.flush()

            student_one = Student(
                organization_id=organization.id,
                branch_id=branch.id,
                student_code="PORTAL-ST-001",
                full_name="Portal Student One",
                status="active",
                user_id=student_one_user.id,
            )
            student_two = Student(
                organization_id=organization.id,
                branch_id=branch.id,
                student_code="PORTAL-ST-002",
                full_name="Portal Student Two",
                status="active",
                user_id=student_two_user.id,
            )
            employee_one = Employee(
                organization_id=organization.id,
                branch_id=branch.id,
                employee_code="PORTAL-EMP-001",
                full_name="Portal Faculty One",
                status="active",
                user_id=faculty_one_user.id,
            )
            employee_two = Employee(
                organization_id=organization.id,
                branch_id=branch.id,
                employee_code="PORTAL-EMP-002",
                full_name="Portal Faculty Two",
                status="active",
                user_id=faculty_two_user.id,
            )
            db.add_all([student_one, student_two, employee_one, employee_two])
            db.flush()

            academic_faculty = Faculty(
                organization_id=organization.id,
                code="PORTAL-FAC",
                name="Portal Test Faculty",
                status="active",
            )
            db.add(academic_faculty)
            db.flush()
            department = Department(
                organization_id=organization.id,
                faculty_id=academic_faculty.id,
                code="PORTAL-DEPT",
                name="Portal Test Department",
                status="active",
            )
            db.add(department)
            db.flush()
            specialization = Specialization(
                organization_id=organization.id,
                department_id=department.id,
                code="PORTAL-IT",
                name="Information Technology",
                status="active",
            )
            db.add(specialization)
            db.flush()

            level = StudyLevel(
                organization_id=organization.id,
                specialization_id=specialization.id,
                code="LEVEL-1",
                name="First Year",
                sequence_no=1,
                status="active",
            )
            academic_year = AcademicYear(
                organization_id=organization.id,
                code="2026-2027",
                name="Academic Year 2026-2027",
                starts_on=date(2026, 9, 1),
                ends_on=date(2027, 6, 30),
                status="active",
            )
            db.add_all([level, academic_year])
            db.flush()

            term = AcademicTerm(
                organization_id=organization.id,
                academic_year_id=academic_year.id,
                code="TERM-1",
                name="First Semester",
                starts_on=date(2026, 9, 1),
                ends_on=date(2027, 1, 31),
                status="active",
            )
            db.add(term)
            db.flush()

            group = AcademicGroup(
                organization_id=organization.id,
                branch_id=branch.id,
                academic_year_id=academic_year.id,
                specialization_id=specialization.id,
                study_level_id=level.id,
                code="PORTAL-GROUP",
                name="First Year - IT",
                status="active",
            )
            db.add(group)
            db.flush()

            enrollment_one = StudentTermEnrollment(
                organization_id=organization.id,
                branch_id=branch.id,
                student_id=student_one.id,
                academic_term_id=term.id,
                academic_group_id=group.id,
                status="enrolled",
            )
            enrollment_two = StudentTermEnrollment(
                organization_id=organization.id,
                branch_id=branch.id,
                student_id=student_two.id,
                academic_term_id=term.id,
                academic_group_id=group.id,
                status="enrolled",
            )
            db.add_all([enrollment_one, enrollment_two])
            db.flush()

            course = Course(
                organization_id=organization.id,
                department_id=department.id,
                code="PORTAL-101",
                name="Portal API Fundamentals",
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
            db.add(CourseOfferingGroup(
                organization_id=organization.id,
                branch_id=branch.id,
                academic_term_id=term.id,
                course_offering_id=offering.id,
                academic_group_id=group.id,
            ))
            db.add_all([
                StudentCourseEnrollment(
                    organization_id=organization.id,
                    branch_id=branch.id,
                    academic_term_id=term.id,
                    student_term_enrollment_id=enrollment_one.id,
                    course_offering_id=offering.id,
                    academic_group_id=group.id,
                    status="enrolled",
                ),
                StudentCourseEnrollment(
                    organization_id=organization.id,
                    branch_id=branch.id,
                    academic_term_id=term.id,
                    student_term_enrollment_id=enrollment_two.id,
                    course_offering_id=offering.id,
                    academic_group_id=group.id,
                    status="enrolled",
                ),
            ])

            room = Room(
                organization_id=organization.id,
                branch_id=branch.id,
                code="PORTAL-ROOM",
                name="Portal Test Room",
                status="active",
            )
            db.add(room)
            db.flush()

            open_lecture = LectureSession(
                organization_id=organization.id,
                branch_id=branch.id,
                academic_term_id=term.id,
                title="Current Portal Lecture",
                starts_at=now - timedelta(minutes=5),
                ends_at=now + timedelta(minutes=55),
                instructor_employee_id=employee_one.id,
                room_id=room.id,
                status="scheduled",
            )
            completed_lecture = LectureSession(
                organization_id=organization.id,
                branch_id=branch.id,
                academic_term_id=term.id,
                title="Completed Portal Lecture",
                starts_at=now - timedelta(hours=4),
                ends_at=now - timedelta(hours=3),
                instructor_employee_id=employee_one.id,
                room_id=room.id,
                status="completed",
                opened_at=now - timedelta(hours=4),
                closed_at=now - timedelta(hours=3),
            )
            other_faculty_lecture = LectureSession(
                organization_id=organization.id,
                branch_id=branch.id,
                academic_term_id=term.id,
                title="Other Faculty Private Lecture",
                starts_at=now + timedelta(hours=1),
                ends_at=now + timedelta(hours=2),
                instructor_employee_id=employee_two.id,
                room_id=room.id,
                status="scheduled",
            )
            db.add_all([open_lecture, completed_lecture, other_faculty_lecture])
            db.flush()

            db.add_all([
                LectureSessionOffering(
                    organization_id=organization.id,
                    branch_id=branch.id,
                    academic_term_id=term.id,
                    lecture_session_id=lecture.id,
                    course_offering_id=offering.id,
                )
                for lecture in (open_lecture, completed_lecture, other_faculty_lecture)
            ])
            db.add_all([
                LectureAttendance(
                    organization_id=organization.id,
                    branch_id=branch.id,
                    academic_term_id=term.id,
                    lecture_session_id=open_lecture.id,
                    student_term_enrollment_id=enrollment_one.id,
                    status="present",
                    source="manual",
                    marked_at=now,
                    recorded_by=str(admin_user.id),
                ),
                LectureAttendance(
                    organization_id=organization.id,
                    branch_id=branch.id,
                    academic_term_id=term.id,
                    lecture_session_id=completed_lecture.id,
                    student_term_enrollment_id=enrollment_two.id,
                    status="late",
                    source="manual",
                    marked_at=now - timedelta(hours=3),
                    recorded_by=str(admin_user.id),
                ),
            ])

            tokens = {
                "student_one": create_session(db, student_one_user.id).token,
                "student_two": create_session(db, student_two_user.id).token,
                "faculty_one": create_session(db, faculty_one_user.id).token,
                "faculty_two": create_session(db, faculty_two_user.id).token,
                "reviewer": create_session(db, reviewer_user.id).token,
            }
            self.reviewer_user_id = reviewer_user.id

            self.organization_id = organization.id
            self.branch_id = branch.id
            self.other_branch_id = branch_two.id
            self.student_one_id = student_one.id
            self.student_two_id = student_two.id
            self.open_lecture_id = open_lecture.id
            self.completed_lecture_id = completed_lecture.id
            self.other_faculty_lecture_id = other_faculty_lecture.id
            self.tokens = tokens

        self.patches = [
            patch.object(attendance_auth, "SessionLocal", self.factory),
            patch.object(student_api, "SessionLocal", self.factory),
            patch.object(faculty_api, "SessionLocal", self.factory),
            patch.object(attendance_corrections_api, "SessionLocal", self.factory),
        ]
        for item in self.patches:
            item.start()

        app = FastAPI()
        app.state.attendance_admin_authorizer = resolve_attendance_admin_principal
        app.include_router(student_router)
        app.include_router(faculty_router)
        app.include_router(attendance_corrections_router)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.client.close()
        for item in reversed(self.patches):
            item.stop()
        self.engine.dispose()

    def headers(self, identity: str, *, branch_id: int | None = None) -> dict[str, str]:
        return {
            "Authorization": "Bearer " + self.tokens[identity],
            "X-Organization-ID": str(self.organization_id),
            "X-Branch-ID": str(branch_id or self.branch_id),
        }

    def test_student_portal_returns_only_the_linked_students_academic_and_attendance_data(self) -> None:
        headers = self.headers("student_one")
        profile = self.client.get("/api/v1/student-portal/profile", headers=headers)
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertEqual(profile.json()["student"]["id"], self.student_one_id)
        self.assertEqual(profile.json()["student"]["student_code"], "PORTAL-ST-001")
        self.assertNotEqual(profile.json()["student"]["id"], self.student_two_id)

        enrollments = self.client.get("/api/v1/student-portal/enrollments", headers=headers)
        self.assertEqual(enrollments.status_code, 200, enrollments.text)
        self.assertEqual(enrollments.json()["student_id"], self.student_one_id)
        self.assertEqual(len(enrollments.json()["items"]), 1)
        self.assertEqual(
            enrollments.json()["items"][0]["specialization"]["name"],
            "Information Technology",
        )
        self.assertEqual(
            enrollments.json()["items"][0]["study_level"]["name"],
            "First Year",
        )

        attendance = self.client.get("/api/v1/student-portal/attendance", headers=headers)
        self.assertEqual(attendance.status_code, 200, attendance.text)
        self.assertEqual(attendance.json()["student_id"], self.student_one_id)
        statuses = {
            row["lecture_session_id"]: row["attendance_status"]
            for row in attendance.json()["items"]
        }
        self.assertEqual(statuses[self.open_lecture_id], "present")
        self.assertEqual(statuses[self.completed_lecture_id], "absent")
        self.assertEqual(attendance.json()["summary"]["present"], 1)
        self.assertEqual(attendance.json()["summary"]["absent"], 1)

        other_headers = self.headers("student_two")
        other_attendance = self.client.get(
            "/api/v1/student-portal/attendance",
            headers=other_headers,
        )
        self.assertEqual(other_attendance.status_code, 200, other_attendance.text)
        other_statuses = {
            row["lecture_session_id"]: row["attendance_status"]
            for row in other_attendance.json()["items"]
        }
        self.assertEqual(other_statuses[self.open_lecture_id], "pending")
        self.assertEqual(other_statuses[self.completed_lecture_id], "late")

    def test_faculty_portal_exposes_only_sessions_assigned_to_its_employee_profile(self) -> None:
        headers = self.headers("faculty_one")
        response = self.client.get("/api/v1/faculty-portal/lectures", headers=headers)
        self.assertEqual(response.status_code, 200, response.text)
        session_ids = {row["id"] for row in response.json()["items"]}
        self.assertEqual(session_ids, {self.open_lecture_id, self.completed_lecture_id})
        self.assertNotIn(self.other_faculty_lecture_id, session_ids)

        forbidden_detail = self.client.get(
            f"/api/v1/faculty-portal/lectures/{self.other_faculty_lecture_id}",
            headers=headers,
        )
        self.assertEqual(forbidden_detail.status_code, 404, forbidden_detail.text)

        forbidden_open = self.client.post(
            f"/api/v1/faculty-portal/lectures/{self.other_faculty_lecture_id}/open",
            headers=headers,
        )
        self.assertEqual(forbidden_open.status_code, 404, forbidden_open.text)

        other_faculty = self.client.get(
            "/api/v1/faculty-portal/lectures",
            headers=self.headers("faculty_two"),
        )
        self.assertEqual(other_faculty.status_code, 200, other_faculty.text)
        self.assertEqual(
            {row["id"] for row in other_faculty.json()["items"]},
            {self.other_faculty_lecture_id},
        )

    def test_faculty_can_open_and_close_only_its_own_session_and_read_its_roster(self) -> None:
        headers = self.headers("faculty_one")
        opened = self.client.post(
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}/open",
            headers=headers,
        )
        self.assertEqual(opened.status_code, 200, opened.text)
        self.assertIsNotNone(opened.json()["lecture"]["opened_at"])
        self.assertIsNone(opened.json()["lecture"]["closed_at"])
        self.assertEqual(opened.json()["lecture"]["status"], "scheduled")

        closed = self.client.post(
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}/close",
            headers=headers,
        )
        self.assertEqual(closed.status_code, 200, closed.text)
        self.assertEqual(closed.json()["lecture"]["status"], "completed")
        self.assertIsNotNone(closed.json()["lecture"]["closed_at"])

        attendance = self.client.get(
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}/attendance",
            headers=headers,
        )
        self.assertEqual(attendance.status_code, 200, attendance.text)
        rows = {row["student_id"]: row for row in attendance.json()["items"]}
        self.assertEqual(rows[self.student_one_id]["attendance_status"], "present")
        self.assertEqual(rows[self.student_two_id]["attendance_status"], "absent")
        self.assertEqual(attendance.json()["summary"]["total"], 2)
        self.assertNotIn("face_embedding_id", rows[self.student_one_id])
        self.assertNotIn("biometric_consent_id", rows[self.student_one_id])

        second_open = self.client.post(
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}/open",
            headers=headers,
        )
        self.assertEqual(second_open.status_code, 409, second_open.text)

    def test_faculty_can_record_manual_attendance_for_its_assigned_open_session(self) -> None:
        headers = self.headers("faculty_one")
        roster = self.client.get(
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}/attendance",
            headers=headers,
        )
        self.assertEqual(roster.status_code, 200, roster.text)
        student_two_row = next(
            row for row in roster.json()["items"]
            if row["student_id"] == self.student_two_id
        )
        enrollment_id = student_two_row["student_term_enrollment_id"]
        endpoint = (
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}"
            f"/attendance/{enrollment_id}"
        )

        unopened = self.client.post(endpoint, headers=headers, json={"status": "auto"})
        self.assertEqual(unopened.status_code, 409, unopened.text)

        wrong_faculty = self.client.post(
            endpoint, headers=self.headers("faculty_two"), json={"status": "auto"}
        )
        self.assertEqual(wrong_faculty.status_code, 404, wrong_faculty.text)

        student_actor = self.client.post(
            endpoint, headers=self.headers("student_one"), json={"status": "auto"}
        )
        self.assertEqual(student_actor.status_code, 403, student_actor.text)

        opened = self.client.post(
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}/open",
            headers=headers,
        )
        self.assertEqual(opened.status_code, 200, opened.text)

        marked = self.client.post(endpoint, headers=headers, json={"status": "auto"})
        self.assertEqual(marked.status_code, 201, marked.text)
        self.assertEqual(marked.json()["status"], "present")
        self.assertEqual(marked.json()["source"], "manual")

        duplicate = self.client.post(endpoint, headers=headers, json={"status": "auto"})
        self.assertEqual(duplicate.status_code, 409, duplicate.text)

        student_attendance = self.client.get(
            "/api/v1/student-portal/attendance",
            headers=self.headers("student_two"),
        )
        self.assertEqual(student_attendance.status_code, 200, student_attendance.text)
        student_row = next(
            row for row in student_attendance.json()["items"]
            if row["lecture_session_id"] == self.open_lecture_id
        )
        self.assertEqual(student_row["attendance_status"], "present")

        closed = self.client.post(
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}/close",
            headers=headers,
        )
        self.assertEqual(closed.status_code, 200, closed.text)
        after_close = self.client.post(endpoint, headers=headers, json={"status": "auto"})
        self.assertEqual(after_close.status_code, 409, after_close.text)

    def test_faculty_can_record_excused_attendance_only_with_a_reason(self) -> None:
        headers = self.headers("faculty_one")
        roster = self.client.get(
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}/attendance",
            headers=headers,
        )
        enrollment_id = next(
            row["student_term_enrollment_id"]
            for row in roster.json()["items"]
            if row["student_id"] == self.student_two_id
        )
        endpoint = (
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}"
            f"/attendance/{enrollment_id}"
        )

        opened = self.client.post(
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}/open",
            headers=headers,
        )
        self.assertEqual(opened.status_code, 200, opened.text)

        missing_reason = self.client.post(
            endpoint, headers=headers, json={"status": "excused"}
        )
        self.assertEqual(missing_reason.status_code, 422, missing_reason.text)

        marked = self.client.post(
            endpoint,
            headers=headers,
            json={"status": "excused", "reason": "إذن طبي معتمد"},
        )
        self.assertEqual(marked.status_code, 201, marked.text)
        self.assertEqual(marked.json()["status"], "excused")
        self.assertEqual(marked.json()["reason"], "إذن طبي معتمد")

    def test_faculty_manual_attendance_applies_the_thirty_minute_late_threshold(self) -> None:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        with self.factory.begin() as db:
            lecture = db.get(LectureSession, self.open_lecture_id)
            lecture.starts_at = now - timedelta(minutes=45)
            lecture.ends_at = now + timedelta(minutes=15)

        headers = self.headers("faculty_one")
        roster = self.client.get(
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}/attendance",
            headers=headers,
        )
        enrollment_id = next(
            row["student_term_enrollment_id"]
            for row in roster.json()["items"]
            if row["student_id"] == self.student_two_id
        )
        opened = self.client.post(
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}/open",
            headers=headers,
        )
        self.assertEqual(opened.status_code, 200, opened.text)

        marked = self.client.post(
            f"/api/v1/faculty-portal/lectures/{self.open_lecture_id}"
            f"/attendance/{enrollment_id}",
            headers=headers,
            json={"status": "auto"},
        )
        self.assertEqual(marked.status_code, 201, marked.text)
        self.assertEqual(marked.json()["status"], "late")

    def test_student_correction_request_is_self_scoped_and_approval_updates_attendance_with_audit(self) -> None:
        student_headers = self.headers("student_one")
        created = self.client.post(
            f"/api/v1/student-portal/attendance/{self.completed_lecture_id}/correction-requests",
            headers=student_headers,
            json={
                "requested_status": "present",
                "reason": "كنت حاضراً ولم يظهر التسجيل في القائمة.",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        request_id = created.json()["request_id"]
        self.assertEqual(created.json()["previous_status"], "absent")
        self.assertEqual(created.json()["status"], "pending")

        duplicate = self.client.post(
            f"/api/v1/student-portal/attendance/{self.completed_lecture_id}/correction-requests",
            headers=student_headers,
            json={
                "requested_status": "late",
                "reason": "طلب ثانٍ غير مسموح أثناء المراجعة.",
            },
        )
        self.assertEqual(duplicate.status_code, 409, duplicate.text)

        student_history = self.client.get(
            "/api/v1/student-portal/attendance/correction-requests",
            headers=student_headers,
        )
        self.assertEqual(student_history.status_code, 200, student_history.text)
        self.assertEqual(len(student_history.json()["items"]), 1)
        self.assertEqual(student_history.json()["items"][0]["request_id"], request_id)
        self.assertEqual(student_history.json()["items"][0]["events"][0]["action"], "requested")

        other_student_history = self.client.get(
            "/api/v1/student-portal/attendance/correction-requests",
            headers=self.headers("student_two"),
        )
        self.assertEqual(other_student_history.status_code, 200, other_student_history.text)
        self.assertEqual(other_student_history.json()["items"], [])

        denied_student_review = self.client.get(
            "/api/v1/admin/attendance-corrections",
            headers=student_headers,
        )
        self.assertEqual(denied_student_review.status_code, 403, denied_student_review.text)

        reviewer_headers = self.headers("reviewer")
        pending = self.client.get(
            "/api/v1/admin/attendance-corrections?status=pending",
            headers=reviewer_headers,
        )
        self.assertEqual(pending.status_code, 200, pending.text)
        self.assertEqual(pending.json()["items"][0]["request_id"], request_id)
        self.assertEqual(pending.json()["items"][0]["student_id"], self.student_one_id)

        approved = self.client.post(
            f"/api/v1/admin/attendance-corrections/{request_id}/decision",
            headers=reviewer_headers,
            json={"decision": "approve", "review_reason": "تمت مراجعة الإثباتات."},
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["status"], "approved")
        self.assertEqual(approved.json()["attendance_status"], "present")

        attendance = self.client.get(
            "/api/v1/student-portal/attendance",
            headers=student_headers,
        )
        self.assertEqual(attendance.status_code, 200, attendance.text)
        corrected = next(
            row for row in attendance.json()["items"]
            if row["lecture_session_id"] == self.completed_lecture_id
        )
        self.assertEqual(corrected["attendance_status"], "present")
        self.assertEqual(corrected["source"], "manual")

        final_history = self.client.get(
            "/api/v1/student-portal/attendance/correction-requests",
            headers=student_headers,
        )
        item = final_history.json()["items"][0]
        self.assertEqual(item["status"], "approved")
        self.assertEqual([event["action"] for event in item["events"]], ["requested", "approved"])
        self.assertEqual(item["events"][1]["actor_type"], "admin")
        self.assertEqual(item["events"][1]["actor_id"], str(self.reviewer_user_id))
        self.assertEqual(item["events"][1]["attendance_status_before"], "absent")
        self.assertEqual(item["events"][1]["attendance_status_after"], "present")

        with self.factory() as db:
            audit_events = db.scalars(
                select(LectureAttendanceCorrectionEvent)
                .where(LectureAttendanceCorrectionEvent.request_id == request_id)
                .order_by(LectureAttendanceCorrectionEvent.event_id)
            ).all()
            self.assertEqual(len(audit_events), 2)
            self.assertEqual(
                db.get(LectureAttendanceCorrectionRequest, request_id).reviewed_by,
                str(self.reviewer_user_id),
            )

        repeated_decision = self.client.post(
            f"/api/v1/admin/attendance-corrections/{request_id}/decision",
            headers=reviewer_headers,
            json={"decision": "reject", "review_reason": "لا يمكن تغيير قرار معتمد."},
        )
        self.assertEqual(repeated_decision.status_code, 409, repeated_decision.text)

    def test_rejected_correction_keeps_existing_attendance_unchanged(self) -> None:
        student_headers = self.headers("student_two")
        created = self.client.post(
            f"/api/v1/student-portal/attendance/{self.completed_lecture_id}/correction-requests",
            headers=student_headers,
            json={
                "requested_status": "excused",
                "reason": "لدي عذر موثق عن حضور هذه المحاضرة.",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        request_id = created.json()["request_id"]
        rejected = self.client.post(
            f"/api/v1/admin/attendance-corrections/{request_id}/decision",
            headers=self.headers("reviewer"),
            json={
                "decision": "reject",
                "review_reason": "المستند المرفق لا يثبت العذر المطلوب.",
            },
        )
        self.assertEqual(rejected.status_code, 200, rejected.text)
        self.assertEqual(rejected.json()["status"], "rejected")
        self.assertEqual(rejected.json()["attendance_status"], "late")

        attendance = self.client.get(
            "/api/v1/student-portal/attendance",
            headers=student_headers,
        )
        row = next(
            item for item in attendance.json()["items"]
            if item["lecture_session_id"] == self.completed_lecture_id
        )
        self.assertEqual(row["attendance_status"], "late")

        bad_rejection = self.client.post(
            f"/api/v1/admin/attendance-corrections/{request_id}/decision",
            headers=self.headers("reviewer"),
            json={"decision": "reject", "review_reason": "لا"},
        )
        self.assertEqual(bad_rejection.status_code, 422, bad_rejection.text)

    def test_student_cannot_request_correction_for_an_uncompleted_lecture_or_same_status(self) -> None:
        headers = self.headers("student_one")
        not_completed = self.client.post(
            f"/api/v1/student-portal/attendance/{self.open_lecture_id}/correction-requests",
            headers=headers,
            json={"requested_status": "late", "reason": "أريد تغيير سجل هذه المحاضرة."},
        )
        self.assertEqual(not_completed.status_code, 409, not_completed.text)

        same_status = self.client.post(
            f"/api/v1/student-portal/attendance/{self.completed_lecture_id}/correction-requests",
            headers=headers,
            json={"requested_status": "absent", "reason": "الحالة لا تحتاج إلى تغيير."},
        )
        self.assertEqual(same_status.status_code, 422, same_status.text)

    def test_portal_permissions_and_branch_scope_fail_closed(self) -> None:
        student_on_faculty_api = self.client.get(
            "/api/v1/faculty-portal/lectures",
            headers=self.headers("student_one"),
        )
        self.assertEqual(student_on_faculty_api.status_code, 403)

        faculty_on_student_api = self.client.get(
            "/api/v1/student-portal/profile",
            headers=self.headers("faculty_one"),
        )
        self.assertEqual(faculty_on_student_api.status_code, 403)

        wrong_branch = self.client.get(
            "/api/v1/student-portal/profile",
            headers=self.headers("student_one", branch_id=self.other_branch_id),
        )
        self.assertEqual(wrong_branch.status_code, 403)


if __name__ == "__main__":
    unittest.main()
