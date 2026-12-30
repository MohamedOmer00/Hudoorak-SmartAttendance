from __future__ import annotations

import unittest

from sqlalchemy import create_engine, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base
from backend.models.branch import Branch
from backend.models.employee import Employee
from backend.models.membership import Membership
from backend.models.membership_role import MembershipRole
from backend.models.organization import Organization
from backend.models.permission import Permission
from backend.models.role import Role
from backend.models.role_permission import RolePermission
from backend.models.student import Student
from backend.models.user import User
from backend.modules.accounts.application.identity_provisioning_service import (
    ProvisioningConfigurationError,
    ProvisioningConflictError,
    ProvisioningNotFoundError,
    provision_faculty_identity,
    provision_student_identity,
)
from backend.modules.authorization.application.authorization_service import PermissionDeniedError
from backend.modules.authorization.application.role_assignment_service import grant_role


ADMIN_PERMISSION_CODES = {
    "identity.users.manage",
    "identity.memberships.manage",
    "academic.students.manage",
    "academic.schedule.manage",
}
STUDENT_PERMISSION_CODES = {
    "student.profile.read",
    "student.attendance.read",
    "student.attendance.corrections.request",
}
FACULTY_PERMISSION_CODES = {
    "faculty.lectures.read",
    "faculty.lecture_sessions.open",
    "faculty.lecture_sessions.close",
    "faculty.attendance.read",
    "faculty.attendance.manual",
}


class IdentityProvisioningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables = [
            Organization.__table__,
            Branch.__table__,
            User.__table__,
            Membership.__table__,
            Role.__table__,
            Permission.__table__,
            RolePermission.__table__,
            MembershipRole.__table__,
            Student.__table__,
            Employee.__table__,
        ]

    def setUp(self):
        # Each test receives a fresh in-memory database. A shared StaticPool
        # database would preserve rows between tests and create false conflicts.
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(self.engine, "connect")
        def enable_foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(self.engine, tables=self.tables)
        self.factory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
        )

        with self.factory.begin() as db:
            organization = Organization(
                name="Provisioning Test Institution",
                code="PROVISIONING-TEST",
                status="active",
            )
            db.add(organization)
            db.flush()

            branch = Branch(
                organization_id=organization.id,
                name="Provisioning Test Branch",
                code="PROVISIONING-BRANCH",
                status="active",
            )
            admin = User(
                email="provisioning-admin@example.invalid",
                password_hash="test-only-admin-hash",
                is_active=True,
            )
            db.add_all([branch, admin])
            db.flush()

            admin_membership = Membership(
                user_id=admin.id,
                organization_id=organization.id,
                status="active",
            )
            db.add(admin_membership)
            db.flush()

            all_permission_codes = (
                ADMIN_PERMISSION_CODES
                | STUDENT_PERMISSION_CODES
                | FACULTY_PERMISSION_CODES
            )
            permissions = {
                code: Permission(
                    code=code,
                    name=code,
                    description="Synthetic permission for isolated tests.",
                )
                for code in all_permission_codes
            }
            db.add_all(permissions.values())
            db.flush()

            admin_role = Role(
                organization_id=organization.id,
                code="bootstrap_branch_admin_test",
                name="Test Branch Administrator",
                is_system=False,
                is_active=True,
            )
            student_role = Role(
                organization_id=None,
                code="student",
                name="Student",
                description="Restricted test student role.",
                is_system=True,
                is_active=True,
            )
            faculty_role = Role(
                organization_id=None,
                code="faculty",
                name="Faculty Member",
                description="Restricted test faculty role.",
                is_system=True,
                is_active=True,
            )
            db.add_all([admin_role, student_role, faculty_role])
            db.flush()

            db.add_all([
                RolePermission(role_id=admin_role.id, permission_id=permissions[code].id)
                for code in ADMIN_PERMISSION_CODES
            ])
            db.add_all([
                RolePermission(role_id=student_role.id, permission_id=permissions[code].id)
                for code in STUDENT_PERMISSION_CODES
            ])
            db.add_all([
                RolePermission(role_id=faculty_role.id, permission_id=permissions[code].id)
                for code in FACULTY_PERMISSION_CODES
            ])
            db.add(MembershipRole(
                membership_id=admin_membership.id,
                organization_id=organization.id,
                role_id=admin_role.id,
                branch_id=branch.id,
                granted_by=admin.id,
            ))
            db.flush()

            self.organization_id = organization.id
            self.branch_id = branch.id
            self.admin_user_id = admin.id
            self.admin_role_id = admin_role.id
            self.student_role_id = student_role.id
            self.faculty_role_id = faculty_role.id

    def tearDown(self):
        self.engine.dispose()

    def _student(self, **overrides):
        values = {
            "actor_user_id": self.admin_user_id,
            "organization_id": self.organization_id,
            "branch_id": self.branch_id,
            "email": "student.one@example.invalid",
            "password": "StudentPassphrase-2026",
            "student_code": "ST-1001",
            "full_name": "Synthetic Student One",
        }
        values.update(overrides)
        with self.factory.begin() as db:
            return provision_student_identity(db, **values)

    def _faculty(self, **overrides):
        values = {
            "actor_user_id": self.admin_user_id,
            "organization_id": self.organization_id,
            "branch_id": self.branch_id,
            "email": "faculty.one@example.invalid",
            "password": "FacultyPassphrase-2026",
            "employee_code": "EMP-1001",
            "full_name": "Synthetic Faculty One",
        }
        values.update(overrides)
        with self.factory.begin() as db:
            return provision_faculty_identity(db, **values)

    def _count(self, model, **filters):
        with self.factory() as db:
            statement = select(func.count()).select_from(model)
            for field, value in filters.items():
                statement = statement.where(getattr(model, field) == value)
            return db.scalar(statement)

    def test_student_provisioning_creates_account_membership_profile_and_fixed_role(self):
        result = self._student()

        self.assertEqual(result["role"]["code"], "student")
        self.assertTrue(result["created"]["user"])
        self.assertTrue(result["created"]["membership"])
        self.assertTrue(result["created"]["profile"])
        self.assertNotIn("password", result)
        self.assertNotIn("password_hash", str(result))

        with self.factory() as db:
            user = db.get(User, result["user"]["id"])
            profile = db.get(Student, result["student"]["id"])
            membership = db.get(Membership, result["membership"]["id"])
            assignment = db.get(MembershipRole, result["role"]["assignment_id"])
            self.assertIsNotNone(user.password_hash)
            self.assertNotEqual(user.password_hash, "StudentPassphrase-2026")
            self.assertEqual(profile.user_id, user.id)
            self.assertEqual(membership.user_id, user.id)
            self.assertEqual(membership.status, "active")
            self.assertEqual(assignment.branch_id, self.branch_id)
            self.assertEqual(assignment.granted_by, self.admin_user_id)

    def test_faculty_provisioning_creates_employee_and_faculty_role_only(self):
        result = self._faculty()

        self.assertEqual(result["role"]["code"], "faculty")
        self.assertTrue(result["created"]["profile"])
        self.assertEqual(result["employee"]["employee_code"], "EMP-1001")

        with self.factory() as db:
            employee = db.get(Employee, result["employee"]["id"])
            user = db.get(User, result["user"]["id"])
            self.assertEqual(employee.user_id, user.id)
            self.assertEqual(employee.email, user.email)
            assignments = db.scalars(
                select(MembershipRole).where(
                    MembershipRole.membership_id == result["membership"]["id"],
                    MembershipRole.revoked_at.is_(None),
                )
            ).all()
            self.assertEqual(len(assignments), 1)
            self.assertEqual(assignments[0].role_id, self.faculty_role_id)

    def test_existing_user_and_existing_student_profile_can_be_linked(self):
        with self.factory.begin() as db:
            existing_user = User(
                email="existing.student@example.invalid",
                password_hash="test-only-hash",
                is_active=True,
            )
            db.add(existing_user)
            db.flush()
            existing_student = Student(
                organization_id=self.organization_id,
                branch_id=self.branch_id,
                student_code="ST-EXISTING",
                full_name="Existing Student Profile",
                status="active",
            )
            db.add(existing_student)
            db.flush()
            existing_user_id = existing_user.id
            existing_student_id = existing_student.id

        with self.factory.begin() as db:
            result = provision_student_identity(
                db,
                actor_user_id=self.admin_user_id,
                organization_id=self.organization_id,
                branch_id=self.branch_id,
                user_id=existing_user_id,
                student_id=existing_student_id,
            )

        self.assertFalse(result["created"]["user"])
        self.assertFalse(result["created"]["profile"])
        self.assertTrue(result["created"]["membership"])
        self.assertEqual(result["student"]["id"], existing_student_id)
        self.assertEqual(self._count(User), 2)
        self.assertEqual(self._count(Student, user_id=existing_user_id), 1)

    def test_one_account_can_be_both_student_and_faculty_without_duplicate_membership(self):
        student_result = self._student()

        faculty_result = self._faculty(
            user_id=student_result["user"]["id"],
            email=None,
            password=None,
            employee_code="EMP-1002",
            full_name="Dual Role Test Person",
        )

        self.assertEqual(faculty_result["user"]["id"], student_result["user"]["id"])
        self.assertFalse(faculty_result["created"]["user"])
        self.assertFalse(faculty_result["created"]["membership"])
        self.assertEqual(self._count(Membership, user_id=student_result["user"]["id"]), 1)
        self.assertEqual(self._count(Student, user_id=student_result["user"]["id"]), 1)
        self.assertEqual(self._count(Employee, user_id=student_result["user"]["id"]), 1)
        self.assertEqual(
            self._count(MembershipRole, membership_id=student_result["membership"]["id"]),
            2,
        )

    def test_duplicate_student_number_rolls_back_new_user_and_membership(self):
        with self.factory.begin() as db:
            db.add(Student(
                organization_id=self.organization_id,
                branch_id=self.branch_id,
                student_code="ST-DUPLICATE",
                full_name="Already Registered Student",
                status="active",
            ))

        with self.assertRaises(IntegrityError):
            with self.factory.begin() as db:
                provision_student_identity(
                    db,
                    actor_user_id=self.admin_user_id,
                    organization_id=self.organization_id,
                    branch_id=self.branch_id,
                    email="must.rollback@example.invalid",
                    password="RollbackPassphrase-2026",
                    student_code="ST-DUPLICATE",
                    full_name="Duplicate Registration",
                )

        with self.factory() as db:
            self.assertIsNone(db.scalar(
                select(User).where(User.email == "must.rollback@example.invalid")
            ))
        self.assertEqual(self._count(Membership), 1)
        self.assertEqual(self._count(Student, student_code="ST-DUPLICATE"), 1)

    def test_profile_from_another_branch_is_not_linkable_and_rolls_back_account(self):
        with self.factory.begin() as db:
            other_branch = Branch(
                organization_id=self.organization_id,
                name="Other Branch",
                code="OTHER-BRANCH",
                status="active",
            )
            db.add(other_branch)
            db.flush()
            other_student = Student(
                organization_id=self.organization_id,
                branch_id=other_branch.id,
                student_code="ST-OTHER-BRANCH",
                full_name="Other Branch Student",
                status="active",
            )
            db.add(other_student)
            db.flush()
            other_student_id = other_student.id

        with self.assertRaises(ProvisioningNotFoundError):
            with self.factory.begin() as db:
                provision_student_identity(
                    db,
                    actor_user_id=self.admin_user_id,
                    organization_id=self.organization_id,
                    branch_id=self.branch_id,
                    email="cross.branch@example.invalid",
                    password="CrossBranchPassphrase-2026",
                    student_id=other_student_id,
                )
        with self.factory() as db:
            self.assertIsNone(db.scalar(
                select(User).where(User.email == "cross.branch@example.invalid")
            ))

    def test_missing_student_management_permission_denies_before_any_write(self):
        with self.factory.begin() as db:
            permission = db.scalar(
                select(Permission).where(Permission.code == "academic.students.manage")
            )
            grant = db.scalar(
                select(RolePermission).where(
                    RolePermission.role_id == self.admin_role_id,
                    RolePermission.permission_id == permission.id,
                )
            )
            db.delete(grant)

        with self.assertRaises(PermissionDeniedError):
            self._student(email="no.permission@example.invalid")

        with self.factory() as db:
            self.assertIsNone(db.scalar(
                select(User).where(User.email == "no.permission@example.invalid")
            ))

    def test_role_permission_drift_fails_closed_and_rolls_back_everything(self):
        with self.factory.begin() as db:
            admin_permission = db.scalar(
                select(Permission).where(Permission.code == "identity.users.manage")
            )
            db.add(RolePermission(
                role_id=self.student_role_id,
                permission_id=admin_permission.id,
            ))

        with self.assertRaises(ProvisioningConfigurationError):
            self._student(email="role.drift@example.invalid")

        with self.factory() as db:
            self.assertIsNone(db.scalar(
                select(User).where(User.email == "role.drift@example.invalid")
            ))

    def test_general_role_assignment_still_requires_roles_assign(self):
        with self.assertRaises(PermissionDeniedError):
            with self.factory.begin() as db:
                membership = db.scalar(
                    select(Membership).where(
                        Membership.user_id == self.admin_user_id,
                        Membership.organization_id == self.organization_id,
                    )
                )
                grant_role(
                    db,
                    membership_id=membership.id,
                    role_id=self.student_role_id,
                    branch_id=self.branch_id,
                    granted_by=self.admin_user_id,
                    actor_user_id=self.admin_user_id,
                    organization_id=self.organization_id,
                    actor_branch_id=self.branch_id,
                )


if __name__ == "__main__":
    unittest.main()
