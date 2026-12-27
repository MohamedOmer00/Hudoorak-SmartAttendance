from __future__ import annotations

import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base
from backend.models.academic import (
    AcademicCalendarLock,
    AcademicHistoricalMappingBatch,
    AcademicHistoricalMappingEvent,
    AcademicGroup,
    AcademicStage,
    AcademicTerm,
    AcademicYear,
    Department,
    Faculty,
    Specialization,
    StudentTermEnrollment,
    StudentEnrollmentStatusEvent,
    StudyLevel,
)
from backend.models.branch import Branch
from backend.models.biometric_consent import BiometricConsent
from backend.models.courses import Course, CourseOffering, CourseOfferingGroup, StudentCourseEnrollment, StudentCourseEnrollmentEvent, LectureSession, LectureSessionOffering, LectureAttendance
from backend.models.employee import Employee
from backend.models.membership import Membership
from backend.models.membership_role import MembershipRole
from backend.models.organization import Organization
from backend.models.permission import Permission
from backend.models.role import Role
from backend.models.role_permission import RolePermission
from backend.models.student import Student
from backend.models.user import User
from backend.models.user_session import UserSession
from backend.models.room import Room
from backend.modules.accounts.application.session_service import create_session
from backend.modules.attendance import attendance_auth
from backend.modules.attendance.attendance_auth import resolve_attendance_admin_principal
from backend.modules.dashboard import (
    academic_admin_api,
    academic_historical_mapping_api,
    course_admin_api,
    identity_admin_api,
    role_admin_api,
    schedule_admin_api,
    student_admin_api,
)


ALL_PERMISSION_CODES = (
    "attendance.points.manage",
    "attendance.devices.manage",
    "retention.holds.manage",
    "attendance.gate.correct",
    "attendance.gate.manual",
    "roles.assign",
    "identity.users.manage",
    "identity.memberships.manage",
    "academic.structure.manage",
    "academic.students.manage",
    "academic.enrollments.manage",
    "academic.courses.manage",
    "academic.schedule.manage",
    "academic.lecture_attendance.manual",
)
ACADEMIC_EMPLOYEE_PERMISSIONS = (
    "academic.structure.manage",
    "academic.students.manage",
    "academic.enrollments.manage",
    "academic.courses.manage",
    "academic.schedule.manage",
)


class AdminPermissionBoundaryHttpTests(unittest.TestCase):
    """HTTP-level permission and tenant/branch boundary tests."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tables = [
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
            BiometricConsent.__table__,
            Faculty.__table__,
            Department.__table__,
            Specialization.__table__,
            AcademicStage.__table__,
            AcademicCalendarLock.__table__,
            AcademicHistoricalMappingBatch.__table__,
            AcademicHistoricalMappingEvent.__table__,
            AcademicYear.__table__,
            AcademicTerm.__table__,
            StudyLevel.__table__,
            AcademicGroup.__table__,
            StudentTermEnrollment.__table__,
            StudentEnrollmentStatusEvent.__table__,
            Course.__table__,
            CourseOffering.__table__,
            CourseOfferingGroup.__table__,
            StudentCourseEnrollment.__table__,
            StudentCourseEnrollmentEvent.__table__,
            Employee.__table__,
            Room.__table__,
            LectureSession.__table__,
            LectureSessionOffering.__table__,
            LectureAttendance.__table__,
        ]

    def setUp(self) -> None:
        # A fresh database per test keeps organization codes, users, and roles isolated.
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.SessionFactory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
        )
        Base.metadata.create_all(self.engine, tables=self.tables)
        self.patches = [
            patch.object(attendance_auth, "SessionLocal", self.SessionFactory),
            patch.object(identity_admin_api, "SessionLocal", self.SessionFactory),
            patch.object(role_admin_api, "SessionLocal", self.SessionFactory),
            patch.object(academic_admin_api, "SessionLocal", self.SessionFactory),
            patch.object(academic_historical_mapping_api, "SessionLocal", self.SessionFactory),
            patch.object(student_admin_api, "SessionLocal", self.SessionFactory),
            patch.object(course_admin_api, "SessionLocal", self.SessionFactory),
            patch.object(schedule_admin_api, "SessionLocal", self.SessionFactory),
        ]
        for item in self.patches:
            item.start()

        self.tokens: dict[str, str] = {}
        with self.SessionFactory.begin() as db:
            org_a = Organization(name="Permission Test Institution A", code="PT-A", status="active")
            org_b = Organization(name="Permission Test Institution B", code="PT-B", status="active")
            db.add_all([org_a, org_b])
            db.flush()

            branch_a1 = Branch(
                organization_id=org_a.id,
                name="Institution A - Branch 1",
                code="A-1",
                status="active",
            )
            branch_a2 = Branch(
                organization_id=org_a.id,
                name="Institution A - Branch 2",
                code="A-2",
                status="active",
            )
            branch_b1 = Branch(
                organization_id=org_b.id,
                name="Institution B - Branch 1",
                code="B-1",
                status="active",
            )
            db.add_all([branch_a1, branch_a2, branch_b1])
            db.flush()

            self.org_a_id = org_a.id
            self.org_b_id = org_b.id
            self.branch_a1_id = branch_a1.id
            self.branch_a2_id = branch_a2.id
            self.branch_b1_id = branch_b1.id

            permissions = {
                code: Permission(code=code, name=code)
                for code in ALL_PERMISSION_CODES
            }
            db.add_all(permissions.values())
            db.flush()

            def new_user(key: str) -> User:
                user = User(
                    email=f"{key}@permission-test.invalid",
                    password_hash="test-only-not-used-for-login",
                    is_active=True,
                )
                db.add(user)
                db.flush()
                return user

            def new_membership(user: User, organization: Organization) -> Membership:
                membership = Membership(
                    user_id=user.id,
                    organization_id=organization.id,
                    status="active",
                )
                db.add(membership)
                db.flush()
                return membership

            admin = new_user("system-admin")
            academic_a1 = new_user("academic-a1")
            academic_a2 = new_user("academic-a2")
            no_permissions = new_user("active-member-no-permissions")

            admin_membership = new_membership(admin, org_a)
            academic_a1_membership = new_membership(academic_a1, org_a)
            academic_a2_membership = new_membership(academic_a2, org_a)
            new_membership(no_permissions, org_a)
            # An active membership in Institution B still grants no permissions by itself.
            new_membership(no_permissions, org_b)

            def grant_test_role(
                *,
                membership: Membership,
                organization: Organization,
                branch: Branch,
                role_code: str,
                permission_codes: tuple[str, ...],
                granted_by: User,
            ) -> None:
                role = Role(
                    organization_id=organization.id,
                    code=role_code,
                    name=role_code,
                    is_system=False,
                    is_active=True,
                )
                db.add(role)
                db.flush()
                db.add_all([
                    RolePermission(role_id=role.id, permission_id=permissions[code].id)
                    for code in permission_codes
                ])
                db.add(MembershipRole(
                    membership_id=membership.id,
                    organization_id=organization.id,
                    role_id=role.id,
                    branch_id=branch.id,
                    granted_by=granted_by.id,
                ))

            grant_test_role(
                membership=admin_membership,
                organization=org_a,
                branch=branch_a1,
                role_code="test_system_administrator",
                permission_codes=ALL_PERMISSION_CODES,
                granted_by=admin,
            )
            grant_test_role(
                membership=academic_a1_membership,
                organization=org_a,
                branch=branch_a1,
                role_code="test_academic_employee_a1",
                permission_codes=ACADEMIC_EMPLOYEE_PERMISSIONS,
                granted_by=admin,
            )
            grant_test_role(
                membership=academic_a2_membership,
                organization=org_a,
                branch=branch_a2,
                role_code="test_academic_employee_a2",
                permission_codes=ACADEMIC_EMPLOYEE_PERMISSIONS,
                granted_by=admin,
            )

            for key, user in (
                ("admin", admin),
                ("academic_a1", academic_a1),
                ("academic_a2", academic_a2),
                ("no_permissions", no_permissions),
            ):
                self.tokens[key] = create_session(db, user.id).token

        app = FastAPI()
        app.state.attendance_admin_authorizer = resolve_attendance_admin_principal
        app.include_router(identity_admin_api.router)
        app.include_router(role_admin_api.router)
        app.include_router(academic_admin_api.router)
        app.include_router(academic_historical_mapping_api.router)
        app.include_router(student_admin_api.router)
        app.include_router(course_admin_api.router)
        app.include_router(schedule_admin_api.router)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.client.close()
        for item in reversed(self.patches):
            item.stop()
        self.engine.dispose()

    def headers(
        self,
        actor: str,
        organization_id: int | None = None,
        branch_id: int | None = None,
    ) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.tokens[actor]}",
            "X-Organization-ID": str(organization_id or self.org_a_id),
            "X-Branch-ID": str(branch_id or self.branch_a1_id),
        }

    def test_system_administrator_can_manage_identity_and_academic_structure(self) -> None:
        headers = self.headers("admin")
        users = self.client.get("/api/v1/admin/identity/users", headers=headers)
        memberships = self.client.get("/api/v1/admin/identity/memberships", headers=headers)
        faculty = self.client.post(
            "/api/v1/admin/academic/resources/faculties",
            headers=headers,
            json={"code": "SCI", "name": "Science"},
        )

        self.assertEqual(users.status_code, 200, users.text)
        self.assertEqual(memberships.status_code, 200, memberships.text)
        self.assertEqual(faculty.status_code, 201, faculty.text)
        self.assertEqual(faculty.json()["code"], "SCI")

    def test_academic_employee_can_manage_academic_domains(self) -> None:
        headers = self.headers("academic_a1")
        faculty = self.client.get("/api/v1/admin/academic/resources/faculties", headers=headers)
        enrollments = self.client.get("/api/v1/admin/academic/enrollments", headers=headers)
        students = self.client.get("/api/v1/admin/students", headers=headers)
        courses = self.client.get("/api/v1/admin/courses/catalog", headers=headers)
        employees = self.client.get("/api/v1/admin/schedule/employees", headers=headers)

        self.assertEqual(faculty.status_code, 200, faculty.text)
        self.assertEqual(enrollments.status_code, 200, enrollments.text)
        self.assertEqual(students.status_code, 200, students.text)
        self.assertEqual(courses.status_code, 200, courses.text)
        self.assertEqual(employees.status_code, 200, employees.text)

    def test_stage_calendar_is_shared_and_rejects_overlapping_terms(self) -> None:
        headers = self.headers("academic_a1")

        faculty = self.client.post(
            "/api/v1/admin/academic/resources/faculties",
            headers=headers,
            json={"code": "F-ACA", "name": "Faculty"},
        )
        self.assertEqual(faculty.status_code, 201, faculty.text)
        department = self.client.post(
            "/api/v1/admin/academic/resources/departments",
            headers=headers,
            json={"faculty_id": faculty.json()["id"], "code": "D-ACA", "name": "Department"},
        )
        self.assertEqual(department.status_code, 201, department.text)

        specializations = []
        for code, name in (("IT", "Information Technology"), ("IS", "Information Systems")):
            response = self.client.post(
                "/api/v1/admin/academic/resources/specializations",
                headers=headers,
                json={"department_id": department.json()["id"], "code": code, "name": name},
            )
            self.assertEqual(response.status_code, 201, response.text)
            specializations.append(response.json())

        stage = self.client.post(
            "/api/v1/admin/academic/resources/stages",
            headers=headers,
            json={"department_id": department.json()["id"], "code": "YEAR-1", "name": "السنة الأولى", "sequence_no": 1},
        )
        self.assertEqual(stage.status_code, 201, stage.text)

        other_department = self.client.post(
            "/api/v1/admin/academic/resources/departments",
            headers=headers,
            json={"faculty_id": faculty.json()["id"], "code": "D-OTHER", "name": "Other Department"},
        )
        self.assertEqual(other_department.status_code, 201, other_department.text)
        other_stage = self.client.post(
            "/api/v1/admin/academic/resources/stages",
            headers=headers,
            json={"department_id": other_department.json()["id"], "code": "OTHER-YEAR", "name": "Other Department Stage", "sequence_no": 1},
        )
        self.assertEqual(other_stage.status_code, 201, other_stage.text)
        mismatched_department_level = self.client.post(
            "/api/v1/admin/academic/resources/levels",
            headers=headers,
            json={
                "specialization_id": specializations[0]["id"],
                "academic_stage_id": other_stage.json()["id"],
                "code": "BAD-DEPT",
                "name": "Wrong Department Level",
                "sequence_no": 99,
            },
        )
        self.assertEqual(mismatched_department_level.status_code, 422, mismatched_department_level.text)

        year = self.client.post(
            "/api/v1/admin/academic/resources/years",
            headers=headers,
            json={"code": "AY-TEST", "name": "Academic Test Year", "starts_on": "2026-09-01", "ends_on": "2027-06-30"},
        )
        self.assertEqual(year.status_code, 201, year.text)

        term = self.client.post(
            "/api/v1/admin/academic/resources/terms",
            headers=headers,
            json={
                "academic_year_id": year.json()["id"],
                "academic_stage_id": stage.json()["id"],
                "code": "S1",
                "name": "Semester One",
                "starts_on": "2026-09-01",
                "ends_on": "2027-01-15",
            },
        )
        self.assertEqual(term.status_code, 201, term.text)

        touching_term = self.client.post(
            "/api/v1/admin/academic/resources/terms",
            headers=headers,
            json={
                "academic_year_id": year.json()["id"],
                "academic_stage_id": stage.json()["id"],
                "code": "S2-TOUCHING",
                "name": "Semester touching final day",
                "starts_on": "2027-01-15",
                "ends_on": "2027-06-30",
            },
        )
        self.assertEqual(touching_term.status_code, 409, touching_term.text)

        levels = []
        groups = []
        for index, specialization in enumerate(specializations, start=1):
            level = self.client.post(
                "/api/v1/admin/academic/resources/levels",
                headers=headers,
                json={
                    "specialization_id": specialization["id"],
                    "academic_stage_id": stage.json()["id"],
                    "code": f"L{index}",
                    "name": f"Level {index}",
                    "sequence_no": 1,
                },
            )
            self.assertEqual(level.status_code, 201, level.text)
            levels.append(level.json())
            group = self.client.post(
                "/api/v1/admin/academic/resources/groups",
                headers=headers,
                json={
                    "academic_year_id": year.json()["id"],
                    "specialization_id": specialization["id"],
                    "study_level_id": level.json()["id"],
                    "code": f"G{index}",
                    "name": f"Group {index}",
                },
            )
            self.assertEqual(group.status_code, 201, group.text)
            self.assertEqual(group.json()["academic_stage_id"], stage.json()["id"])
            groups.append(group.json())

        # Both specializations reuse the same stage and term; no duplicate
        # semester rows are created for each specialization.
        self.assertEqual(len({group["academic_stage_id"] for group in groups}), 1)
        self.assertEqual(term.json()["academic_stage_id"], stage.json()["id"])

        duplicate_level = self.client.post(
            "/api/v1/admin/academic/resources/levels",
            headers=headers,
            json={
                "specialization_id": specializations[0]["id"],
                "academic_stage_id": stage.json()["id"],
                "code": "L1-DUPLICATE",
                "name": "Duplicate Stage Level",
                "sequence_no": 2,
            },
        )
        self.assertEqual(duplicate_level.status_code, 409, duplicate_level.text)

        second_stage = self.client.post(
            "/api/v1/admin/academic/resources/stages",
            headers=headers,
            json={"department_id": department.json()["id"], "code": "YEAR-2", "name": "السنة الثانية", "sequence_no": 2},
        )
        self.assertEqual(second_stage.status_code, 201, second_stage.text)
        second_level = self.client.post(
            "/api/v1/admin/academic/resources/levels",
            headers=headers,
            json={
                "specialization_id": specializations[0]["id"],
                "academic_stage_id": second_stage.json()["id"],
                "code": "L1-Y2",
                "name": "Level 1 - Year 2",
                "sequence_no": 2,
            },
        )
        self.assertEqual(second_level.status_code, 201, second_level.text)
        second_group = self.client.post(
            "/api/v1/admin/academic/resources/groups",
            headers=headers,
            json={
                "academic_year_id": year.json()["id"],
                "specialization_id": specializations[0]["id"],
                "study_level_id": second_level.json()["id"],
                "code": "G-Y2",
                "name": "Group Year 2",
            },
        )
        self.assertEqual(second_group.status_code, 201, second_group.text)

        transfer_group = self.client.post(
            "/api/v1/admin/academic/resources/groups",
            headers=headers,
            json={
                "academic_year_id": year.json()["id"],
                "specialization_id": specializations[0]["id"],
                "study_level_id": levels[0]["id"],
                "code": "G1-B",
                "name": "Second Group for Same Stage",
            },
        )
        self.assertEqual(transfer_group.status_code, 201, transfer_group.text)

        second_year = self.client.post(
            "/api/v1/admin/academic/resources/years",
            headers=headers,
            json={"code": "AY-TEST-2", "name": "Academic Test Year 2", "starts_on": "2027-09-01", "ends_on": "2028-06-30"},
        )
        self.assertEqual(second_year.status_code, 201, second_year.text)
        second_year_group = self.client.post(
            "/api/v1/admin/academic/resources/groups",
            headers=headers,
            json={
                "academic_year_id": second_year.json()["id"],
                "specialization_id": specializations[0]["id"],
                "study_level_id": levels[0]["id"],
                "code": "G-YEAR-2",
                "name": "Group in Second Year",
            },
        )
        self.assertEqual(second_year_group.status_code, 201, second_year_group.text)
        self.assertEqual(second_year_group.json()["academic_stage_id"], stage.json()["id"])

        course = self.client.post(
            "/api/v1/admin/courses/catalog",
            headers=headers,
            json={"department_id": department.json()["id"], "code": "COURSE-STAGE", "name": "Stage Scoped Course"},
        )
        self.assertEqual(course.status_code, 201, course.text)
        mismatched_offering = self.client.post(
            "/api/v1/admin/courses/offerings",
            headers=headers,
            json={
                "course_id": course.json()["id"],
                "academic_term_id": term.json()["id"],
                "specialization_id": specializations[0]["id"],
                "study_level_id": second_level.json()["id"],
            },
        )
        self.assertEqual(mismatched_offering.status_code, 422, mismatched_offering.text)

        valid_offering = self.client.post(
            "/api/v1/admin/courses/offerings",
            headers=headers,
            json={
                "course_id": course.json()["id"],
                "academic_term_id": term.json()["id"],
                "specialization_id": specializations[0]["id"],
                "study_level_id": levels[0]["id"],
            },
        )
        self.assertEqual(valid_offering.status_code, 201, valid_offering.text)
        self.assertEqual(valid_offering.json()["academic_stage_id"], stage.json()["id"])
        self.assertEqual(valid_offering.json()["academic_year_id"], year.json()["id"])

        second_valid_offering = self.client.post(
            "/api/v1/admin/courses/offerings",
            headers=headers,
            json={
                "course_id": course.json()["id"],
                "academic_term_id": term.json()["id"],
                "specialization_id": specializations[1]["id"],
                "study_level_id": levels[1]["id"],
            },
        )
        self.assertEqual(second_valid_offering.status_code, 201, second_valid_offering.text)

        with self.SessionFactory.begin() as db:
            shared_session = LectureSession(
                organization_id=self.org_a_id,
                branch_id=self.branch_a1_id,
                academic_term_id=term.json()["id"],
                title="Shared Stage Lecture",
                starts_at=datetime(2026, 10, 1, 9, 0, tzinfo=timezone.utc),
                ends_at=datetime(2026, 10, 1, 10, 0, tzinfo=timezone.utc),
                status="scheduled",
            )
            db.add(shared_session)
            db.flush()
            shared_session_id = shared_session.id

        term_date_change = self.client.patch(
            f"/api/v1/admin/academic/resources/terms/{term.json()['id']}",
            headers=headers,
            json={"ends_on": "2026-09-30"},
        )
        self.assertEqual(term_date_change.status_code, 409, term_date_change.text)
        year_date_change = self.client.patch(
            f"/api/v1/admin/academic/resources/years/{year.json()['id']}",
            headers=headers,
            json={"ends_on": "2026-09-30"},
        )
        self.assertEqual(year_date_change.status_code, 409, year_date_change.text)

        with self.SessionFactory.begin() as db:
            legacy_course = Course(
                organization_id=self.org_a_id,
                department_id=department.json()["id"],
                code="COURSE-LEGACY-UNMAPPED",
                name="Legacy Unmapped Course",
            )
            db.add(legacy_course)
            db.flush()
            legacy_offering = CourseOffering(
                organization_id=self.org_a_id,
                branch_id=self.branch_a1_id,
                academic_term_id=term.json()["id"],
                academic_year_id=None,
                academic_stage_id=None,
                course_id=legacy_course.id,
                specialization_id=specializations[0]["id"],
                study_level_id=levels[0]["id"],
                status="active",
            )
            db.add(legacy_offering)
            db.flush()
            legacy_offering_id = legacy_offering.id

        legacy_group_attach = self.client.post(
            f"/api/v1/admin/courses/offerings/{legacy_offering_id}/groups",
            headers=headers,
            json={"academic_group_id": groups[0]["id"]},
        )
        self.assertEqual(legacy_group_attach.status_code, 409, legacy_group_attach.text)
        legacy_session_attach = self.client.post(
            f"/api/v1/admin/courses/sessions/{shared_session_id}/offerings",
            headers=headers,
            json={"course_offering_id": legacy_offering_id},
        )
        self.assertEqual(legacy_session_attach.status_code, 409, legacy_session_attach.text)

        for offering in (valid_offering, second_valid_offering):
            linked_session_offering = self.client.post(
                f"/api/v1/admin/courses/sessions/{shared_session_id}/offerings",
                headers=headers,
                json={"course_offering_id": offering.json()["id"]},
            )
            self.assertEqual(linked_session_offering.status_code, 201, linked_session_offering.text)

        duplicate_session_offering = self.client.post(
            f"/api/v1/admin/courses/sessions/{shared_session_id}/offerings",
            headers=headers,
            json={"course_offering_id": valid_offering.json()["id"]},
        )
        self.assertEqual(duplicate_session_offering.status_code, 409, duplicate_session_offering.text)

        wrong_year_course_group = self.client.post(
            f"/api/v1/admin/courses/offerings/{valid_offering.json()['id']}/groups",
            headers=headers,
            json={"academic_group_id": second_year_group.json()["id"]},
        )
        self.assertEqual(wrong_year_course_group.status_code, 422, wrong_year_course_group.text)

        linked_group = self.client.post(
            f"/api/v1/admin/courses/offerings/{valid_offering.json()['id']}/groups",
            headers=headers,
            json={"academic_group_id": groups[0]["id"]},
        )
        self.assertEqual(linked_group.status_code, 201, linked_group.text)
        transfer_group_link = self.client.post(
            f"/api/v1/admin/courses/offerings/{valid_offering.json()['id']}/groups",
            headers=headers,
            json={"academic_group_id": transfer_group.json()["id"]},
        )
        self.assertEqual(transfer_group_link.status_code, 201, transfer_group_link.text)

        with self.SessionFactory.begin() as db:
            student = Student(
                organization_id=self.org_a_id,
                branch_id=self.branch_a1_id,
                student_code="STAGE-MISMATCH-1",
                full_name="Stage Mismatch Test Student",
                status="active",
            )
            db.add(student)
            db.flush()
            student_id = student.id

        mismatched_year_enrollment = self.client.post(
            "/api/v1/admin/academic/enrollments",
            headers=headers,
            json={
                "student_id": student_id,
                "academic_term_id": term.json()["id"],
                "academic_group_id": second_year_group.json()["id"],
            },
        )
        self.assertEqual(mismatched_year_enrollment.status_code, 422, mismatched_year_enrollment.text)

        mismatched_enrollment = self.client.post(
            "/api/v1/admin/academic/enrollments",
            headers=headers,
            json={
                "student_id": student_id,
                "academic_term_id": term.json()["id"],
                "academic_group_id": second_group.json()["id"],
            },
        )
        self.assertEqual(mismatched_enrollment.status_code, 422, mismatched_enrollment.text)

        valid_enrollment = self.client.post(
            "/api/v1/admin/academic/enrollments",
            headers=headers,
            json={
                "student_id": student_id,
                "academic_term_id": term.json()["id"],
                "academic_group_id": groups[0]["id"],
            },
        )
        self.assertEqual(valid_enrollment.status_code, 201, valid_enrollment.text)
        self.assertEqual(valid_enrollment.json()["academic_stage_id"], stage.json()["id"])

        wrong_specialization_transfer = self.client.post(
            f"/api/v1/admin/academic/enrollments/{valid_enrollment.json()['id']}:transfer",
            headers=headers,
            json={"academic_group_id": groups[1]["id"], "reason": "Should not change specialization"},
        )
        self.assertEqual(wrong_specialization_transfer.status_code, 422, wrong_specialization_transfer.text)

        transferred = self.client.post(
            f"/api/v1/admin/academic/enrollments/{valid_enrollment.json()['id']}:transfer",
            headers=headers,
            json={"academic_group_id": transfer_group.json()["id"], "reason": "Approved group transfer"},
        )
        self.assertEqual(transferred.status_code, 200, transferred.text)
        self.assertEqual(transferred.json()["item"]["academic_group_id"], transfer_group.json()["id"])

        returned_to_original_group = self.client.post(
            f"/api/v1/admin/academic/enrollments/{valid_enrollment.json()['id']}:transfer",
            headers=headers,
            json={"academic_group_id": groups[0]["id"], "reason": "Approved return to original group"},
        )
        self.assertEqual(returned_to_original_group.status_code, 200, returned_to_original_group.text)
        self.assertEqual(returned_to_original_group.json()["item"]["academic_group_id"], groups[0]["id"])

        transfer_history = self.client.get(
            f"/api/v1/admin/academic/enrollments/{valid_enrollment.json()['id']}/history",
            headers=headers,
        )
        self.assertEqual(transfer_history.status_code, 200, transfer_history.text)
        self.assertEqual(len(transfer_history.json()["items"]), 2)
        self.assertEqual(transfer_history.json()["items"][-1]["action"], "transfer")
        self.assertEqual(transfer_history.json()["items"][-1]["from_group_id"], transfer_group.json()["id"])
        self.assertEqual(transfer_history.json()["items"][-1]["to_group_id"], groups[0]["id"])

        with self.SessionFactory() as db:
            course_enrollments = db.scalars(select(StudentCourseEnrollment).order_by(StudentCourseEnrollment.id)).all()
            self.assertEqual(len(course_enrollments), 2)
            self.assertEqual(course_enrollments[0].academic_group_id, groups[0]["id"])
            self.assertEqual(course_enrollments[0].status, "enrolled")
            self.assertIsNone(course_enrollments[0].withdrawal_reason)
            self.assertEqual(course_enrollments[1].academic_group_id, transfer_group.json()["id"])
            self.assertEqual(course_enrollments[1].status, "withdrawn")
            self.assertEqual(course_enrollments[1].withdrawal_reason, "group_transfer")
            self.assertEqual(course_enrollments[0].academic_stage_id, stage.json()["id"])
            self.assertEqual(course_enrollments[0].academic_year_id, year.json()["id"])
            course_events = db.scalars(
                select(StudentCourseEnrollmentEvent).order_by(StudentCourseEnrollmentEvent.id)
            ).all()
            self.assertEqual(
                [event.action for event in course_events],
                [
                    "withdrawn_for_group_transfer",
                    "withdrawn_for_group_transfer",
                    "reactivated_after_group_return",
                ],
            )

        attendance_values = {
            "organization_id": self.org_a_id,
            "branch_id": self.branch_a1_id,
            "academic_term_id": term.json()["id"],
            "lecture_session_id": shared_session_id,
            "student_term_enrollment_id": valid_enrollment.json()["id"],
            "status": "present",
            "source": "manual",
        }
        with self.SessionFactory.begin() as db:
            db.add(LectureAttendance(**attendance_values))
        with self.assertRaises(IntegrityError):
            with self.SessionFactory.begin() as db:
                db.add(LectureAttendance(**attendance_values))

        overlap = self.client.post(
            "/api/v1/admin/academic/resources/terms",
            headers=headers,
            json={
                "academic_year_id": year.json()["id"],
                "academic_stage_id": stage.json()["id"],
                "code": "S1-OVERLAP",
                "name": "Overlapping Semester",
                "starts_on": "2026-12-01",
                "ends_on": "2027-02-01",
            },
        )
        self.assertEqual(overlap.status_code, 409, overlap.text)

        second_term = self.client.post(
            "/api/v1/admin/academic/resources/terms",
            headers=headers,
            json={
                "academic_year_id": year.json()["id"],
                "academic_stage_id": stage.json()["id"],
                "code": "S2",
                "name": "Semester Two",
                "starts_on": "2027-02-01",
                "ends_on": "2027-06-30",
            },
        )
        self.assertEqual(second_term.status_code, 201, second_term.text)

        third_term = self.client.post(
            "/api/v1/admin/academic/resources/terms",
            headers=headers,
            json={
                "academic_year_id": year.json()["id"],
                "academic_stage_id": stage.json()["id"],
                "code": "S3",
                "name": "Unexpected Third Semester",
                "starts_on": "2027-01-16",
                "ends_on": "2027-01-31",
            },
        )
        self.assertEqual(third_term.status_code, 409, third_term.text)


    def test_historical_mapping_preview_requires_second_admin_and_preserves_legacy_history(self) -> None:
        with self.SessionFactory.begin() as db:
            faculty = Faculty(organization_id=self.org_a_id, code="HIST-F", name="Historical Faculty")
            db.add(faculty)
            db.flush()
            department = Department(
                organization_id=self.org_a_id, faculty_id=faculty.id,
                code="HIST-D", name="Historical Department",
            )
            db.add(department)
            db.flush()
            specialization = Specialization(
                organization_id=self.org_a_id, department_id=department.id,
                code="HIST-S", name="Historical Specialization",
            )
            stage = AcademicStage(
                organization_id=self.org_a_id, department_id=department.id,
                code="HIST-Y1", name="Historical Stage One", sequence_no=1,
            )
            year = AcademicYear(
                organization_id=self.org_a_id, code="HIST-AY",
                name="Historical Academic Year",
                starts_on=datetime(2026, 9, 1).date(),
                ends_on=datetime(2027, 6, 30).date(),
            )
            db.add_all([specialization, stage, year])
            db.flush()
            term = AcademicTerm(
                organization_id=self.org_a_id, academic_year_id=year.id,
                academic_stage_id=None, code="HIST-S1", name="Historical Semester",
                starts_on=datetime(2026, 9, 1).date(),
                ends_on=datetime(2027, 1, 15).date(),
            )
            level = StudyLevel(
                organization_id=self.org_a_id, specialization_id=specialization.id,
                department_id=None, academic_stage_id=None,
                code="HIST-L1", name="Historical Level One", sequence_no=1,
            )
            db.add_all([term, level])
            db.flush()
            group = AcademicGroup(
                organization_id=self.org_a_id, branch_id=self.branch_a1_id,
                academic_year_id=year.id, specialization_id=specialization.id,
                study_level_id=level.id, academic_stage_id=None,
                code="HIST-G1", name="Historical Group One",
            )
            student = Student(
                organization_id=self.org_a_id, branch_id=self.branch_a1_id,
                student_code="HIST-ST-1", full_name="Historical Student",
            )
            course = Course(
                organization_id=self.org_a_id, department_id=department.id,
                code="HIST-C1", name="Historical Course",
            )
            db.add_all([group, student, course])
            db.flush()
            term_enrollment = StudentTermEnrollment(
                organization_id=self.org_a_id, branch_id=self.branch_a1_id,
                student_id=student.id, academic_term_id=term.id,
                academic_year_id=None, academic_stage_id=None,
                academic_group_id=group.id, status="completed",
            )
            db.add(term_enrollment)
            db.flush()
            offering = CourseOffering(
                organization_id=self.org_a_id, branch_id=self.branch_a1_id,
                academic_term_id=term.id, academic_year_id=None, academic_stage_id=None,
                course_id=course.id, specialization_id=specialization.id,
                study_level_id=level.id, status="closed",
            )
            db.add(offering)
            db.flush()
            offering_group = CourseOfferingGroup(
                organization_id=self.org_a_id, branch_id=self.branch_a1_id,
                academic_term_id=term.id, academic_year_id=None, academic_stage_id=None,
                course_offering_id=offering.id, academic_group_id=group.id,
            )
            db.add(offering_group)
            db.flush()
            student_course = StudentCourseEnrollment(
                organization_id=self.org_a_id, branch_id=self.branch_a1_id,
                academic_term_id=term.id, academic_year_id=None, academic_stage_id=None,
                student_term_enrollment_id=term_enrollment.id,
                course_offering_id=offering.id, academic_group_id=group.id,
                status="withdrawn", withdrawal_reason="manual",
            )
            db.add(student_course)
            db.flush()
            source_ids = {
                "level": level.id, "term": term.id, "group": group.id,
                "term_enrollment": term_enrollment.id, "offering": offering.id,
                "offering_group": offering_group.id, "student_course": student_course.id,
                "stage": stage.id, "department": department.id, "year": year.id,
            }

        # Take an actual SQLite backup and direct the administrative API at the
        # restored database. This exercises the workflow against a restored copy,
        # not the source connection used to create the historical fixture.
        import sqlite3
        import tempfile
        from pathlib import Path
        from sqlalchemy import create_engine, event
        from sqlalchemy.orm import sessionmaker
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from backend.modules.attendance.api import AttendanceAdminPrincipal

        with tempfile.TemporaryDirectory(prefix="hudoorak-historical-restore-") as tmp:
            restored_path = Path(tmp) / "restored-legacy-snapshot.sqlite"
            source_connection = self.engine.raw_connection()
            destination = sqlite3.connect(restored_path)
            source_connection.driver_connection.backup(destination)
            destination.close()
            source_connection.close()

            restored_engine = create_engine(
                f"sqlite:///{restored_path.as_posix()}",
                connect_args={"check_same_thread": False},
            )

            @event.listens_for(restored_engine, "connect")
            def enable_restored_foreign_keys(connection, record):
                cursor = connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

            restored_factory = sessionmaker(
                bind=restored_engine, autoflush=False, expire_on_commit=False,
            )
            mapping_patch = patch.object(
                academic_historical_mapping_api, "SessionLocal", restored_factory,
            )
            mapping_patch.start()
            app = FastAPI()
            def resolve_test_actor(request):
                user_id = request.headers.get("X-Test-Actor", "historical-preview-user")
                return AttendanceAdminPrincipal(
                    user_id=user_id,
                    organization_id=self.org_a_id,
                    branch_id=self.branch_a1_id,
                    permissions=(
                        frozenset({"academic.structure.manage"})
                        if user_id == "structure-only"
                        else frozenset({"academic.structure.manage", "academic.enrollments.manage"})
                    ),
                )
            app.state.attendance_admin_authorizer = resolve_test_actor
            app.include_router(academic_historical_mapping_api.router)
            client = TestClient(app)
            headers = {
                "X-Organization-ID": str(self.org_a_id),
                "X-Branch-ID": str(self.branch_a1_id),
                "X-Test-Actor": "historical-preview-user",
            }
            mapping_payload = {
                "reason": "ربط السجلات التاريخية بعد مراجعة الوثائق الأصلية.",
                "levels": [{
                    "study_level_id": source_ids["level"],
                    "department_id": source_ids["department"],
                    "academic_stage_id": source_ids["stage"],
                }],
                "terms": [{
                    "academic_term_id": source_ids["term"],
                    "academic_stage_id": source_ids["stage"],
                }],
            }
            try:
                structure_only_headers = {**headers, "X-Test-Actor": "structure-only"}
                denied = client.get(
                    "/api/v1/admin/academic/historical-mappings/unmapped",
                    headers=structure_only_headers,
                )
                self.assertEqual(denied.status_code, 403, denied.text)
                unmapped = client.get("/api/v1/admin/academic/historical-mappings/unmapped", headers=headers)
                self.assertEqual(unmapped.status_code, 200, unmapped.text)
                self.assertEqual(len(unmapped.json()["levels"]), 1)
                self.assertEqual(len(unmapped.json()["terms"]), 1)
                preview = client.post(
                    "/api/v1/admin/academic/historical-mappings/preview",
                    headers=headers,
                    json=mapping_payload,
                )
                self.assertEqual(preview.status_code, 201, preview.text)
                batch = preview.json()
                self.assertEqual(batch["status"], "ready", batch)
                self.assertEqual(batch["blocker_count"], 0)
                self.assertEqual(batch["mapped_rows"], 7)
                self.assertEqual(
                    batch["counts"],
                    {
                        "academic_groups": 1,
                        "academic_terms": 1,
                        "course_offering_groups": 1,
                        "course_offerings": 1,
                        "student_course_enrollments": 1,
                        "student_term_enrollments": 1,
                        "study_levels": 1,
                    },
                )

                self_apply = client.post(
                    f"/api/v1/admin/academic/historical-mappings/{batch['id']}/apply",
                    headers=headers,
                    json={},
                )
                self.assertEqual(self_apply.status_code, 409, self_apply.text)
                with restored_factory() as db:
                    self.assertIsNone(db.get(StudyLevel, source_ids["level"]).academic_stage_id)
                    self.assertIsNone(db.get(AcademicTerm, source_ids["term"]).academic_stage_id)

                reviewer_headers = {**headers, "X-Test-Actor": "independent-academic-reviewer"}
                applied = client.post(
                    f"/api/v1/admin/academic/historical-mappings/{batch['id']}/apply",
                    headers=reviewer_headers,
                    json={},
                )
                self.assertEqual(applied.status_code, 200, applied.text)
                self.assertEqual(applied.json()["status"], "applied")
                self.assertEqual(applied.json()["reviewed_by"], "independent-academic-reviewer")
                self.assertEqual(applied.json()["mapped_rows"], 7)

                with restored_factory() as db:
                    mapped_level = db.get(StudyLevel, source_ids["level"])
                    mapped_term = db.get(AcademicTerm, source_ids["term"])
                    mapped_group = db.get(AcademicGroup, source_ids["group"])
                    mapped_enrollment = db.get(StudentTermEnrollment, source_ids["term_enrollment"])
                    mapped_offering = db.get(CourseOffering, source_ids["offering"])
                    mapped_link = db.get(CourseOfferingGroup, source_ids["offering_group"])
                    mapped_student_course = db.get(StudentCourseEnrollment, source_ids["student_course"])
                    expected_stage = source_ids["stage"]
                    expected_year = source_ids["year"]
                    self.assertEqual(mapped_level.academic_stage_id, expected_stage)
                    self.assertEqual(mapped_level.department_id, source_ids["department"])
                    self.assertEqual(mapped_term.academic_stage_id, expected_stage)
                    self.assertEqual(mapped_group.academic_stage_id, expected_stage)
                    self.assertEqual(mapped_enrollment.academic_stage_id, expected_stage)
                    self.assertEqual(mapped_enrollment.academic_year_id, expected_year)
                    self.assertEqual(mapped_offering.academic_stage_id, expected_stage)
                    self.assertEqual(mapped_offering.academic_year_id, expected_year)
                    self.assertEqual(mapped_link.academic_stage_id, expected_stage)
                    self.assertEqual(mapped_link.academic_year_id, expected_year)
                    self.assertEqual(mapped_student_course.academic_stage_id, expected_stage)
                    self.assertEqual(mapped_student_course.academic_year_id, expected_year)
                    self.assertEqual(mapped_student_course.status, "withdrawn")
                    self.assertEqual(mapped_student_course.withdrawal_reason, "manual")
                    self.assertEqual(db.query(AcademicHistoricalMappingEvent).count(), 7)

                events = client.get(
                    f"/api/v1/admin/academic/historical-mappings/{batch['id']}/events",
                    headers=reviewer_headers,
                )
                self.assertEqual(events.status_code, 200, events.text)
                self.assertEqual(len(events.json()["items"]), 7)
                replay = client.post(
                    f"/api/v1/admin/academic/historical-mappings/{batch['id']}/apply",
                    headers=reviewer_headers,
                    json={},
                )
                self.assertEqual(replay.status_code, 409, replay.text)

                # A row changed after preview invalidates the batch. No partial
                # update may be applied from a stale snapshot.
                with restored_factory.begin() as db:
                    stale_group = AcademicGroup(
                        organization_id=self.org_a_id,
                        branch_id=self.branch_a1_id,
                        academic_year_id=source_ids["year"],
                        specialization_id=db.get(StudyLevel, source_ids["level"]).specialization_id,
                        study_level_id=source_ids["level"],
                        academic_stage_id=None,
                        code="HIST-G2",
                        name="Second Historical Group",
                    )
                    db.add(stale_group)
                    db.flush()
                    stale_group_id = stale_group.id
                stale_preview = client.post(
                    "/api/v1/admin/academic/historical-mappings/preview",
                    headers=reviewer_headers,
                    json={
                        "reason": "معاينة مستقلة لمجموعة تاريخية إضافية.",
                        "levels": [],
                        "terms": [],
                    },
                )
                self.assertEqual(stale_preview.status_code, 201, stale_preview.text)
                self.assertEqual(stale_preview.json()["status"], "ready", stale_preview.text)
                with restored_factory.begin() as db:
                    db.get(AcademicGroup, stale_group_id).name = "Changed after preview"
                stale_apply = client.post(
                    f"/api/v1/admin/academic/historical-mappings/{stale_preview.json()['id']}/apply",
                    headers={**reviewer_headers, "X-Test-Actor": "third-independent-reviewer"},
                    json={},
                )
                self.assertEqual(stale_apply.status_code, 200, stale_apply.text)
                self.assertEqual(stale_apply.json()["status"], "stale")
                with restored_factory() as db:
                    self.assertIsNone(db.get(AcademicGroup, stale_group_id).academic_stage_id)
            finally:
                client.close()
                mapping_patch.stop()
                restored_engine.dispose()

    def test_academic_employee_is_denied_identity_and_role_administration(self) -> None:
        headers = self.headers("academic_a1")
        users = self.client.get("/api/v1/admin/identity/users", headers=headers)
        assignment = self.client.post(
            "/api/v1/admin/identity/role-assignments",
            headers=headers,
            json={"membership_id": 1, "role_id": 1, "branch_id": self.branch_a1_id},
        )
        role_update = self.client.put(
            "/api/v1/admin/identity/roles/1",
            headers=headers,
            json={"name": "Edited Role", "description": None, "is_active": True, "permissions": []},
        )

        self.assertEqual(users.status_code, 403, users.text)
        self.assertEqual(assignment.status_code, 403, assignment.text)
        self.assertEqual(role_update.status_code, 403, role_update.text)

    def test_tenant_and_branch_scope_cannot_be_changed_with_headers(self) -> None:
        wrong_branch = self.client.get(
            "/api/v1/admin/students",
            headers=self.headers("academic_a1", self.org_a_id, self.branch_a2_id),
        )
        no_membership_in_other_org = self.client.get(
            "/api/v1/admin/students",
            headers=self.headers("academic_a1", self.org_b_id, self.branch_b1_id),
        )
        active_membership_without_role = self.client.get(
            "/api/v1/admin/students",
            headers=self.headers("no_permissions", self.org_b_id, self.branch_b1_id),
        )
        other_branch_role_used_correctly = self.client.get(
            "/api/v1/admin/students",
            headers=self.headers("academic_a2", self.org_a_id, self.branch_a2_id),
        )
        other_branch_role_cannot_be_reused = self.client.get(
            "/api/v1/admin/students",
            headers=self.headers("academic_a2", self.org_a_id, self.branch_a1_id),
        )

        self.assertEqual(wrong_branch.status_code, 403, wrong_branch.text)
        self.assertEqual(no_membership_in_other_org.status_code, 403, no_membership_in_other_org.text)
        self.assertEqual(active_membership_without_role.status_code, 403, active_membership_without_role.text)
        self.assertEqual(other_branch_role_used_correctly.status_code, 200, other_branch_role_used_correctly.text)
        self.assertEqual(other_branch_role_cannot_be_reused.status_code, 403, other_branch_role_cannot_be_reused.text)

    def test_active_membership_is_not_enough_and_manual_lecture_attendance_is_separate(self) -> None:
        no_permissions = self.client.get(
            "/api/v1/admin/students",
            headers=self.headers("no_permissions"),
        )
        manual_lecture_attendance = self.client.get(
            "/api/v1/admin/schedule/sessions/999/attendance",
            headers=self.headers("academic_a1"),
        )

        self.assertEqual(no_permissions.status_code, 403, no_permissions.text)
        self.assertEqual(manual_lecture_attendance.status_code, 403, manual_lecture_attendance.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
