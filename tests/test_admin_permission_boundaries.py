from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base
from backend.models.academic import (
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
    StudyLevelStage,
)
from backend.models.branch import Branch
from backend.models.courses import Course, CourseOffering, CourseOfferingGroup, StudentCourseEnrollment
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
from backend.modules.accounts.application.session_service import create_session
from backend.modules.attendance import attendance_auth
from backend.modules.attendance.attendance_auth import resolve_attendance_admin_principal
from backend.modules.dashboard import (
    academic_admin_api,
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
            Faculty.__table__,
            Department.__table__,
            Specialization.__table__,
            AcademicYear.__table__,
            AcademicStage.__table__,
            AcademicTerm.__table__,
            StudyLevel.__table__,
            StudyLevelStage.__table__,
            AcademicGroup.__table__,
            StudentTermEnrollment.__table__,
            StudentEnrollmentStatusEvent.__table__,
            Course.__table__,
            CourseOffering.__table__,
            CourseOfferingGroup.__table__,
            StudentCourseEnrollment.__table__,
            Employee.__table__,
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
            structure_only = new_user("academic-structure-only")
            enrollments_only = new_user("academic-enrollments-only")
            students_only = new_user("academic-students-only")

            admin_membership = new_membership(admin, org_a)
            academic_a1_membership = new_membership(academic_a1, org_a)
            academic_a2_membership = new_membership(academic_a2, org_a)
            structure_only_membership = new_membership(structure_only, org_a)
            enrollments_only_membership = new_membership(enrollments_only, org_a)
            students_only_membership = new_membership(students_only, org_a)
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
            for membership, role_code, permission_code in (
                (structure_only_membership, "test_structure_only", "academic.structure.manage"),
                (enrollments_only_membership, "test_enrollments_only", "academic.enrollments.manage"),
                (students_only_membership, "test_students_only", "academic.students.manage"),
            ):
                grant_test_role(
                    membership=membership,
                    organization=org_a,
                    branch=branch_a1,
                    role_code=role_code,
                    permission_codes=(permission_code,),
                    granted_by=admin,
                )

            for key, user in (
                ("admin", admin),
                ("academic_a1", academic_a1),
                ("academic_a2", academic_a2),
                ("structure_only", structure_only),
                ("enrollments_only", enrollments_only),
                ("students_only", students_only),
                ("no_permissions", no_permissions),
            ):
                self.tokens[key] = create_session(db, user.id).token

        app = FastAPI()
        app.state.attendance_admin_authorizer = resolve_attendance_admin_principal
        app.include_router(identity_admin_api.router)
        app.include_router(role_admin_api.router)
        app.include_router(academic_admin_api.router)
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

    def test_shared_stage_can_be_reused_by_multiple_specialization_levels(self) -> None:
        headers = self.headers("admin")
        stage = self.client.post(
            "/api/v1/admin/academic/resources/stages",
            headers=headers,
            json={"code": "LEVEL-1", "name": "المستوى الأول", "sequence_no": 1},
        )
        self.assertEqual(stage.status_code, 201, stage.text)
        stage_id = stage.json()["id"]

        faculty = self.client.post(
            "/api/v1/admin/academic/resources/faculties",
            headers=headers,
            json={"code": "TECH", "name": "كلية التقنية"},
        )
        self.assertEqual(faculty.status_code, 201, faculty.text)
        department = self.client.post(
            "/api/v1/admin/academic/resources/departments",
            headers=headers,
            json={"faculty_id": faculty.json()["id"], "code": "IT", "name": "تقنية المعلومات"},
        )
        self.assertEqual(department.status_code, 201, department.text)

        specialization_ids = []
        for code, name in (("IT", "تقنية المعلومات"), ("IS", "نظم المعلومات")):
            specialization = self.client.post(
                "/api/v1/admin/academic/resources/specializations",
                headers=headers,
                json={"department_id": department.json()["id"], "code": code, "name": name},
            )
            self.assertEqual(specialization.status_code, 201, specialization.text)
            specialization_ids.append(specialization.json()["id"])

        levels = []
        for specialization_id in specialization_ids:
            level = self.client.post(
                "/api/v1/admin/academic/resources/levels",
                headers=headers,
                json={
                    "specialization_id": specialization_id,
                    "academic_stage_id": stage_id,
                    "code": "L1",
                    "name": "المستوى الأول",
                },
            )
            self.assertEqual(level.status_code, 201, level.text)
            levels.append(level.json())

        self.assertEqual([item["academic_stage_id"] for item in levels], [stage_id, stage_id])
        self.assertEqual([item["sequence_no"] for item in levels], [1, 1])

        # One specialization cannot define two different levels for the same
        # institution-wide sequence.
        duplicate_sequence = self.client.post(
            "/api/v1/admin/academic/resources/levels",
            headers=headers,
            json={
                "specialization_id": specialization_ids[0],
                "academic_stage_id": stage_id,
                "code": "L1-SECOND",
                "name": "مستوى مكرر",
            },
        )
        self.assertEqual(duplicate_sequence.status_code, 409, duplicate_sequence.text)

        # A shared stage belonging to another institution cannot be assigned
        # to a specialization in the current institution.
        with self.SessionFactory.begin() as db:
            foreign_stage = AcademicStage(
                organization_id=self.org_b_id,
                code="LEVEL-1",
                name="Foreign Level One",
                sequence_no=1,
                status="active",
            )
            db.add(foreign_stage)
            db.flush()
            foreign_stage_id = foreign_stage.id
        cross_tenant_assignment = self.client.post(
            "/api/v1/admin/academic/resources/levels",
            headers=headers,
            json={
                "specialization_id": specialization_ids[0],
                "academic_stage_id": foreign_stage_id,
                "code": "L1-FOREIGN",
                "name": "مستوى من مؤسسة أخرى",
            },
        )
        self.assertEqual(cross_tenant_assignment.status_code, 422, cross_tenant_assignment.text)

        stages = self.client.get("/api/v1/admin/academic/resources/stages", headers=headers)
        self.assertEqual(stages.status_code, 200, stages.text)
        self.assertEqual(len(stages.json()["items"]), 1)

    def test_terms_are_scoped_to_year_and_shared_stage(self) -> None:
        headers = self.headers("admin")
        stage_ids = []
        for code, name, sequence_no in (
            ("LEVEL-1", "المستوى الأول", 1),
            ("LEVEL-2", "المستوى الثاني", 2),
        ):
            response = self.client.post(
                "/api/v1/admin/academic/resources/stages",
                headers=headers,
                json={"code": code, "name": name, "sequence_no": sequence_no},
            )
            self.assertEqual(response.status_code, 201, response.text)
            stage_ids.append(response.json()["id"])

        year = self.client.post(
            "/api/v1/admin/academic/resources/years",
            headers=headers,
            json={
                "code": "2026-2027",
                "name": "2026-2027",
                "starts_on": "2026-12-27",
                "ends_on": "2027-08-29",
            },
        )
        self.assertEqual(year.status_code, 201, year.text)
        year_id = year.json()["id"]

        term_payload = {
            "academic_year_id": year_id,
            "code": "TERM-1",
            "name": "الفصل الدراسي الأول",
            "starts_on": "2026-12-27",
            "ends_on": "2027-04-30",
        }
        first_stage_term = self.client.post(
            "/api/v1/admin/academic/resources/terms",
            headers=headers,
            json={**term_payload, "academic_stage_id": stage_ids[0]},
        )
        second_stage_same_code = self.client.post(
            "/api/v1/admin/academic/resources/terms",
            headers=headers,
            json={**term_payload, "academic_stage_id": stage_ids[1]},
        )
        duplicate_same_stage = self.client.post(
            "/api/v1/admin/academic/resources/terms",
            headers=headers,
            json={**term_payload, "academic_stage_id": stage_ids[0]},
        )
        self.assertEqual(first_stage_term.status_code, 201, first_stage_term.text)
        self.assertEqual(second_stage_same_code.status_code, 201, second_stage_same_code.text)
        self.assertEqual(first_stage_term.json()["academic_stage_id"], stage_ids[0])
        self.assertEqual(second_stage_same_code.json()["academic_stage_id"], stage_ids[1])
        self.assertEqual(duplicate_same_stage.status_code, 409, duplicate_same_stage.text)

        # The end date is inclusive: the next semester may start only the following day.
        adjacent_term = self.client.post(
            "/api/v1/admin/academic/resources/terms",
            headers=headers,
            json={
                **term_payload,
                "code": "TERM-2",
                "name": "السمستر الثاني",
                "academic_stage_id": stage_ids[0],
                "starts_on": "2027-05-01",
                "ends_on": "2027-08-29",
            },
        )
        self.assertEqual(adjacent_term.status_code, 201, adjacent_term.text)

        overlapping_term = self.client.post(
            "/api/v1/admin/academic/resources/terms",
            headers=headers,
            json={
                **term_payload,
                "code": "TERM-OVERLAP",
                "name": "Overlapping semester",
                "academic_stage_id": stage_ids[0],
                "starts_on": "2027-04-30",
                "ends_on": "2027-05-10",
            },
        )
        self.assertEqual(overlapping_term.status_code, 409, overlapping_term.text)

        # Updating a term excludes itself from the overlap query, but not other terms.
        self_update = self.client.patch(
            f"/api/v1/admin/academic/resources/terms/{adjacent_term.json()['id']}",
            headers=headers,
            json={"name": "السمستر الثاني المعدل"},
        )
        overlapping_update = self.client.patch(
            f"/api/v1/admin/academic/resources/terms/{adjacent_term.json()['id']}",
            headers=headers,
            json={"starts_on": "2027-04-30"},
        )
        self.assertEqual(self_update.status_code, 200, self_update.text)
        self.assertEqual(overlapping_update.status_code, 409, overlapping_update.text)

        outside_year = self.client.post(
            "/api/v1/admin/academic/resources/terms",
            headers=headers,
            json={
                **term_payload,
                "code": "TERM-2",
                "academic_stage_id": stage_ids[0],
                "starts_on": "2027-08-30",
                "ends_on": "2027-09-30",
            },
        )
        self.assertEqual(outside_year.status_code, 422, outside_year.text)

        with self.SessionFactory.begin() as db:
            foreign_stage = AcademicStage(
                organization_id=self.org_b_id,
                code="LEVEL-1",
                name="Foreign Level One",
                sequence_no=1,
                status="active",
            )
            db.add(foreign_stage)
            db.flush()
            foreign_stage_id = foreign_stage.id
        cross_tenant_term = self.client.post(
            "/api/v1/admin/academic/resources/terms",
            headers=headers,
            json={**term_payload, "code": "TERM-FOREIGN", "academic_stage_id": foreign_stage_id},
        )
        self.assertEqual(cross_tenant_term.status_code, 422, cross_tenant_term.text)

        faculty = self.client.post(
            "/api/v1/admin/academic/resources/faculties",
            headers=headers,
            json={"code": "TECH", "name": "كلية التقنية"},
        )
        department = self.client.post(
            "/api/v1/admin/academic/resources/departments",
            headers=headers,
            json={"faculty_id": faculty.json()["id"], "code": "IT", "name": "تقنية المعلومات"},
        )
        specialization = self.client.post(
            "/api/v1/admin/academic/resources/specializations",
            headers=headers,
            json={"department_id": department.json()["id"], "code": "IT", "name": "تقنية المعلومات"},
        )
        self.assertEqual(faculty.status_code, 201, faculty.text)
        self.assertEqual(department.status_code, 201, department.text)
        self.assertEqual(specialization.status_code, 201, specialization.text)

        level_ids = []
        for stage_id, code in ((stage_ids[0], "L1"), (stage_ids[1], "L2")):
            level = self.client.post(
                "/api/v1/admin/academic/resources/levels",
                headers=headers,
                json={
                    "specialization_id": specialization.json()["id"],
                    "academic_stage_id": stage_id,
                    "code": code,
                    "name": code,
                },
            )
            self.assertEqual(level.status_code, 201, level.text)
            level_ids.append(level.json()["id"])

        course = self.client.post(
            "/api/v1/admin/courses/catalog",
            headers=headers,
            json={
                "department_id": department.json()["id"],
                "code": "IT-101",
                "name": "مدخل إلى تقنية المعلومات",
            },
        )
        self.assertEqual(course.status_code, 201, course.text)

        wrong_level_offering = self.client.post(
            "/api/v1/admin/courses/offerings",
            headers=headers,
            json={
                "course_id": course.json()["id"],
                "academic_term_id": first_stage_term.json()["id"],
                "specialization_id": specialization.json()["id"],
                "study_level_id": level_ids[1],
            },
        )
        matching_offering = self.client.post(
            "/api/v1/admin/courses/offerings",
            headers=headers,
            json={
                "course_id": course.json()["id"],
                "academic_term_id": first_stage_term.json()["id"],
                "specialization_id": specialization.json()["id"],
                "study_level_id": level_ids[0],
            },
        )
        self.assertEqual(wrong_level_offering.status_code, 422, wrong_level_offering.text)
        self.assertEqual(matching_offering.status_code, 201, matching_offering.text)


    def test_frozen_enrollment_can_transfer_and_resume_with_course_history(self) -> None:
        headers = self.headers("admin")

        faculty = self.client.post("/api/v1/admin/academic/resources/faculties", headers=headers,
                                   json={"code": "FAC", "name": "Faculty"})
        department = self.client.post("/api/v1/admin/academic/resources/departments", headers=headers,
                                      json={"faculty_id": faculty.json()["id"], "code": "DEP", "name": "Department"})
        spec_source = self.client.post("/api/v1/admin/academic/resources/specializations", headers=headers,
                                       json={"department_id": department.json()["id"], "code": "SRC", "name": "Source"})
        spec_target = self.client.post("/api/v1/admin/academic/resources/specializations", headers=headers,
                                       json={"department_id": department.json()["id"], "code": "DST", "name": "Target"})
        self.assertEqual((faculty.status_code, department.status_code, spec_source.status_code, spec_target.status_code),
                         (201, 201, 201, 201))

        stage_one = self.client.post("/api/v1/admin/academic/resources/stages", headers=headers,
                                     json={"code": "STAGE-1", "name": "Stage One", "sequence_no": 1})
        stage_two = self.client.post("/api/v1/admin/academic/resources/stages", headers=headers,
                                     json={"code": "STAGE-2", "name": "Stage Two", "sequence_no": 2})
        year = self.client.post("/api/v1/admin/academic/resources/years", headers=headers, json={
            "code": "2026-2027", "name": "2026-2027", "starts_on": "2026-12-27", "ends_on": "2027-08-29",
        })
        self.assertEqual((stage_one.status_code, stage_two.status_code, year.status_code), (201, 201, 201))
        term = self.client.post("/api/v1/admin/academic/resources/terms", headers=headers, json={
            "academic_year_id": year.json()["id"], "academic_stage_id": stage_one.json()["id"],
            "code": "TERM-1", "name": "First Term", "starts_on": "2026-12-27", "ends_on": "2027-04-30",
        })
        level_source = self.client.post("/api/v1/admin/academic/resources/levels", headers=headers, json={
            "specialization_id": spec_source.json()["id"], "academic_stage_id": stage_one.json()["id"],
            "code": "L1", "name": "Level One",
        })
        level_target = self.client.post("/api/v1/admin/academic/resources/levels", headers=headers, json={
            "specialization_id": spec_target.json()["id"], "academic_stage_id": stage_one.json()["id"],
            "code": "L1", "name": "Level One",
        })
        source_level_two = self.client.post("/api/v1/admin/academic/resources/levels", headers=headers, json={
            "specialization_id": spec_source.json()["id"], "academic_stage_id": stage_two.json()["id"],
            "code": "L2", "name": "Level Two",
        })
        self.assertEqual((term.status_code, level_source.status_code, level_target.status_code, source_level_two.status_code),
                         (201, 201, 201, 201))

        source_group = self.client.post("/api/v1/admin/academic/resources/groups", headers=headers, json={
            "academic_year_id": year.json()["id"], "specialization_id": spec_source.json()["id"],
            "study_level_id": level_source.json()["id"], "code": "SRC-A", "name": "Source Group",
        })
        target_group = self.client.post("/api/v1/admin/academic/resources/groups", headers=headers, json={
            "academic_year_id": year.json()["id"], "specialization_id": spec_target.json()["id"],
            "study_level_id": level_target.json()["id"], "code": "DST-A", "name": "Target Group",
        })
        self.assertEqual((source_group.status_code, target_group.status_code), (201, 201))

        source_course = self.client.post("/api/v1/admin/courses/catalog", headers=headers, json={
            "department_id": department.json()["id"], "code": "SRC-101", "name": "Source Course",
        })
        target_course = self.client.post("/api/v1/admin/courses/catalog", headers=headers, json={
            "department_id": department.json()["id"], "code": "DST-101", "name": "Target Course",
        })
        source_offering = self.client.post("/api/v1/admin/courses/offerings", headers=headers, json={
            "course_id": source_course.json()["id"], "academic_term_id": term.json()["id"],
            "specialization_id": spec_source.json()["id"], "study_level_id": level_source.json()["id"],
        })
        target_offering = self.client.post("/api/v1/admin/courses/offerings", headers=headers, json={
            "course_id": target_course.json()["id"], "academic_term_id": term.json()["id"],
            "specialization_id": spec_target.json()["id"], "study_level_id": level_target.json()["id"],
        })
        self.assertEqual((source_offering.status_code, target_offering.status_code), (201, 201))
        source_link = self.client.post(f"/api/v1/admin/courses/offerings/{source_offering.json()['id']}/groups",
                                       headers=headers, json={"academic_group_id": source_group.json()["id"]})
        target_link = self.client.post(f"/api/v1/admin/courses/offerings/{target_offering.json()['id']}/groups",
                                       headers=headers, json={"academic_group_id": target_group.json()["id"]})
        self.assertEqual((source_link.status_code, target_link.status_code), (201, 201))

        with self.SessionFactory.begin() as db:
            student = Student(
                organization_id=self.org_a_id, branch_id=self.branch_a1_id,
                student_code="FREEZE-TRANSFER-01", full_name="Freeze Transfer Test",
                status="active",
            )
            db.add(student)
            db.flush()
            student_id = student.id

        enrollment = self.client.post("/api/v1/admin/academic/enrollments", headers=headers, json={
            "student_id": student_id, "academic_term_id": term.json()["id"],
            "academic_group_id": source_group.json()["id"],
        })
        self.assertEqual(enrollment.status_code, 201, enrollment.text)
        enrollment_id = enrollment.json()["id"]

        active_group_deactivation = self.client.patch(
            f"/api/v1/admin/academic/resources/groups/{source_group.json()['id']}",
            headers=headers, json={"status": "inactive"},
        )
        self.assertEqual(active_group_deactivation.status_code, 409, active_group_deactivation.text)

        suspended = self.client.post(f"/api/v1/admin/academic/enrollments/{enrollment_id}:suspend",
                                     headers=headers, json={"reason": "Temporary suspension"})
        self.assertEqual(suspended.status_code, 200, suspended.text)
        with self.SessionFactory() as db:
            course_rows = db.query(StudentCourseEnrollment).filter_by(
                student_term_enrollment_id=enrollment_id
            ).all()
            self.assertEqual(len(course_rows), 1)
            self.assertEqual(course_rows[0].status, "frozen")

        deactivated = self.client.patch(
            f"/api/v1/admin/academic/resources/groups/{source_group.json()['id']}",
            headers=headers, json={"status": "inactive"},
        )
        self.assertEqual(deactivated.status_code, 200, deactivated.text)

        remapped_level = self.client.patch(
            f"/api/v1/admin/academic/resources/levels/{level_source.json()['id']}",
            headers=headers, json={"academic_stage_id": stage_two.json()["id"]},
        )
        changed_group_context = self.client.patch(
            f"/api/v1/admin/academic/resources/groups/{source_group.json()['id']}",
            headers=headers, json={"study_level_id": source_level_two.json()["id"]},
        )
        self.assertEqual(remapped_level.status_code, 409, remapped_level.text)
        self.assertEqual(changed_group_context.status_code, 409, changed_group_context.text)

        transferred = self.client.post(
            f"/api/v1/admin/academic/enrollments/{enrollment_id}:transfer",
            headers=headers,
            json={"academic_group_id": target_group.json()["id"], "reason": "Move from inactive group"},
        )
        self.assertEqual(transferred.status_code, 200, transferred.text)
        self.assertEqual(transferred.json()["item"]["status"], "frozen")
        self.assertEqual(transferred.json()["item"]["academic_group_id"], target_group.json()["id"])

        resumed = self.client.post(
            f"/api/v1/admin/academic/enrollments/{enrollment_id}:resume",
            headers=headers, json={"reason": "Resume in replacement group"},
        )
        self.assertEqual(resumed.status_code, 200, resumed.text)
        self.assertEqual(resumed.json()["item"]["status"], "enrolled")

        with self.SessionFactory() as db:
            rows = {
                row.course_offering_id: row.status
                for row in db.query(StudentCourseEnrollment).filter_by(
                    student_term_enrollment_id=enrollment_id
                ).all()
            }
            self.assertEqual(rows[source_offering.json()["id"]], "withdrawn")
            self.assertEqual(rows[target_offering.json()["id"]], "enrolled")

        history = self.client.get(f"/api/v1/admin/academic/enrollments/{enrollment_id}/history", headers=headers)
        self.assertEqual(history.status_code, 200, history.text)
        self.assertEqual([event["action"] for event in history.json()["items"]], ["suspend", "transfer", "resume"])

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

    def test_structure_permission_is_independent(self) -> None:
        headers = self.headers("structure_only")
        structure = self.client.get("/api/v1/admin/academic/resources/faculties", headers=headers)
        enrollments = self.client.get("/api/v1/admin/academic/enrollments", headers=headers)
        students = self.client.get("/api/v1/admin/students", headers=headers)

        self.assertEqual(structure.status_code, 200, structure.text)
        self.assertEqual(enrollments.status_code, 403, enrollments.text)
        self.assertEqual(students.status_code, 403, students.text)

    def test_enrollments_permission_is_independent(self) -> None:
        headers = self.headers("enrollments_only")
        structure = self.client.get("/api/v1/admin/academic/resources/faculties", headers=headers)
        enrollments = self.client.get("/api/v1/admin/academic/enrollments", headers=headers)
        students = self.client.get("/api/v1/admin/students", headers=headers)

        self.assertEqual(structure.status_code, 403, structure.text)
        self.assertEqual(enrollments.status_code, 200, enrollments.text)
        self.assertEqual(students.status_code, 403, students.text)

    def test_students_permission_is_independent(self) -> None:
        headers = self.headers("students_only")
        structure = self.client.get("/api/v1/admin/academic/resources/faculties", headers=headers)
        enrollments = self.client.get("/api/v1/admin/academic/enrollments", headers=headers)
        students = self.client.get("/api/v1/admin/students", headers=headers)

        self.assertEqual(structure.status_code, 403, structure.text)
        self.assertEqual(enrollments.status_code, 403, enrollments.text)
        self.assertEqual(students.status_code, 200, students.text)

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
