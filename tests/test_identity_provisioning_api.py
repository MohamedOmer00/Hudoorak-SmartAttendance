from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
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
from backend.models.user_session import UserSession
from backend.modules.accounts.application.session_service import create_session
from backend.modules.accounts.api import auth_api
from backend.modules.accounts.api.auth_api import router as auth_router
from backend.modules.attendance import attendance_auth
from backend.modules.dashboard import identity_provisioning_api
from backend.modules.dashboard.identity_provisioning_api import router as provisioning_router
from backend.modules.attendance.attendance_auth import resolve_attendance_admin_principal


ADMIN_PERMISSIONS = {
    "identity.users.manage",
    "identity.memberships.manage",
    "academic.students.manage",
    "academic.schedule.manage",
}
STUDENT_PERMISSIONS = {
    "student.profile.read",
    "student.attendance.read",
    "student.attendance.corrections.request",
}
FACULTY_PERMISSIONS = {
    "faculty.lectures.read",
    "faculty.lecture_sessions.open",
    "faculty.lecture_sessions.close",
    "faculty.attendance.read",
    "faculty.attendance.manual",
}


class IdentityProvisioningApiLoginTests(unittest.TestCase):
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
        ]
        Base.metadata.create_all(self.engine, tables=tables)
        self.factory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
        )

        with self.factory.begin() as db:
            organization = Organization(
                name="Identity API Integration Institution",
                code="IDENTITY-API-INTEGRATION",
                status="active",
            )
            db.add(organization)
            db.flush()
            branch = Branch(
                organization_id=organization.id,
                name="Integration Branch",
                code="INTEGRATION-BRANCH",
                status="active",
            )
            admin = User(
                email="identity.integration.admin@example.invalid",
                password_hash="test-only-admin-hash",
                is_active=True,
            )
            db.add_all([branch, admin])
            db.flush()
            membership = Membership(
                user_id=admin.id,
                organization_id=organization.id,
                status="active",
            )
            db.add(membership)
            db.flush()

            permission_codes = ADMIN_PERMISSIONS | STUDENT_PERMISSIONS | FACULTY_PERMISSIONS
            permissions = {
                code: Permission(
                    code=code,
                    name=code,
                    description="Synthetic integration permission.",
                )
                for code in permission_codes
            }
            db.add_all(permissions.values())
            db.flush()

            admin_role = Role(
                organization_id=organization.id,
                code="identity_api_test_admin",
                name="Integration Test Administrator",
                is_system=False,
                is_active=True,
            )
            student_role = Role(
                organization_id=None,
                code="student",
                name="Student",
                description="Least privilege student test role.",
                is_system=True,
                is_active=True,
            )
            faculty_role = Role(
                organization_id=None,
                code="faculty",
                name="Faculty Member",
                description="Least privilege faculty test role.",
                is_system=True,
                is_active=True,
            )
            db.add_all([admin_role, student_role, faculty_role])
            db.flush()

            db.add_all([
                RolePermission(role_id=admin_role.id, permission_id=permissions[code].id)
                for code in ADMIN_PERMISSIONS
            ])
            db.add_all([
                RolePermission(role_id=student_role.id, permission_id=permissions[code].id)
                for code in STUDENT_PERMISSIONS
            ])
            db.add_all([
                RolePermission(role_id=faculty_role.id, permission_id=permissions[code].id)
                for code in FACULTY_PERMISSIONS
            ])
            db.add(MembershipRole(
                membership_id=membership.id,
                organization_id=organization.id,
                role_id=admin_role.id,
                branch_id=branch.id,
                granted_by=admin.id,
            ))
            db.flush()

            self.organization_id = organization.id
            self.branch_id = branch.id
            admin_grant = create_session(db, admin.id)
            self.admin_token = admin_grant.token

        self.patches = [
            patch.object(attendance_auth, "SessionLocal", self.factory),
            patch.object(identity_provisioning_api, "SessionLocal", self.factory),
            patch.object(auth_api, "SessionLocal", self.factory),
        ]
        for item in self.patches:
            item.start()

        app = FastAPI()
        app.state.attendance_admin_authorizer = resolve_attendance_admin_principal
        app.include_router(auth_router)
        app.include_router(provisioning_router)
        self.client = TestClient(app)
        self.admin_headers = {
            "Authorization": "Bearer " + self.admin_token,
            "X-Organization-ID": str(self.organization_id),
            "X-Branch-ID": str(self.branch_id),
        }

    def tearDown(self) -> None:
        self.client.close()
        for item in reversed(self.patches):
            item.stop()
        self.engine.dispose()

    def _login_and_check_portal_permissions(
        self,
        *,
        email: str,
        password: str,
        expected_permissions: set[str],
    ) -> tuple[int, dict[str, str]]:
        login = self.client.post(
            "/api/v1/auth/login",
            json={"identifier": email, "password": password},
        )
        self.assertEqual(login.status_code, 200, login.text)
        payload = login.json()
        self.assertTrue(payload["authenticated"])
        self.assertEqual(payload["user"]["email"], email)
        self.assertNotIn("password", payload)
        self.assertNotIn("password_hash", payload)
        self.assertIn("hudoorak_session", self.client.cookies)

        me = self.client.get("/api/v1/auth/me")
        self.assertEqual(me.status_code, 200, me.text)
        self.assertEqual(me.json()["user"]["id"], payload["user"]["id"])

        context = self.client.get(
            "/api/v1/auth/context",
            params={
                "organization_id": self.organization_id,
                "branch_id": self.branch_id,
            },
        )
        self.assertEqual(context.status_code, 200, context.text)
        actual_permissions = set(context.json()["permissions"])
        self.assertEqual(actual_permissions, expected_permissions)

        student_or_faculty_headers = {
            "X-Organization-ID": str(self.organization_id),
            "X-Branch-ID": str(self.branch_id),
            "X-CSRF-Token": self.client.cookies.get("hudoorak_csrf", ""),
        }
        return payload["user"]["id"], student_or_faculty_headers

    def test_student_admin_ui_endpoint_creates_account_and_real_login_is_scoped(self) -> None:
        email = "new.student@example.invalid"
        password = "Student-Integration-Password-2026"
        provisioned = self.client.post(
            "/api/v1/admin/identity/provisioning/students",
            headers=self.admin_headers,
            json={
                "email": email,
                "password": password,
                "student_code": "ST-API-1001",
                "full_name": "Synthetic API Student",
            },
        )
        self.assertEqual(provisioned.status_code, 201, provisioned.text)
        data = provisioned.json()
        self.assertEqual(data["role"]["code"], "student")
        self.assertTrue(data["created"]["user"])
        self.assertTrue(data["created"]["membership"])
        self.assertTrue(data["created"]["profile"])
        self.assertNotIn("password", data)
        self.assertNotIn("password_hash", data)

        with self.factory() as db:
            profile = db.get(Student, data["student"]["id"])
            user = db.get(User, data["user"]["id"])
            membership = db.get(Membership, data["membership"]["id"])
            self.assertEqual(profile.user_id, user.id)
            self.assertEqual(membership.user_id, user.id)
            self.assertNotEqual(user.password_hash, password)

        user_id, scoped_headers = self._login_and_check_portal_permissions(
            email=email,
            password=password,
            expected_permissions=STUDENT_PERMISSIONS,
        )
        denied = self.client.post(
            "/api/v1/admin/identity/provisioning/faculty",
            headers=scoped_headers,
            json={
                "email": "student.cannot.provision@example.invalid",
                "password": "Should-Never-Be-Allowed-2026",
                "employee_code": "EMP-DENIED",
                "full_name": "Must Be Denied",
            },
        )
        self.assertEqual(denied.status_code, 403, denied.text)
        with self.factory() as db:
            self.assertIsNotNone(db.get(User, user_id))
            self.assertIsNone(db.scalar(
                select(User).where(User.email == "student.cannot.provision@example.invalid")
            ))

    def test_faculty_admin_ui_endpoint_creates_account_and_real_login_is_scoped(self) -> None:
        email = "new.faculty@example.invalid"
        password = "Faculty-Integration-Password-2026"
        provisioned = self.client.post(
            "/api/v1/admin/identity/provisioning/faculty",
            headers=self.admin_headers,
            json={
                "email": email,
                "password": password,
                "employee_code": "EMP-API-1001",
                "full_name": "Synthetic API Faculty",
            },
        )
        self.assertEqual(provisioned.status_code, 201, provisioned.text)
        data = provisioned.json()
        self.assertEqual(data["role"]["code"], "faculty")
        self.assertTrue(data["created"]["user"])
        self.assertTrue(data["created"]["membership"])
        self.assertTrue(data["created"]["profile"])
        self.assertNotIn("password", data)
        self.assertNotIn("password_hash", data)

        with self.factory() as db:
            profile = db.get(Employee, data["employee"]["id"])
            user = db.get(User, data["user"]["id"])
            membership = db.get(Membership, data["membership"]["id"])
            self.assertEqual(profile.user_id, user.id)
            self.assertEqual(profile.email, email)
            self.assertEqual(membership.user_id, user.id)
            self.assertNotEqual(user.password_hash, password)

        user_id, scoped_headers = self._login_and_check_portal_permissions(
            email=email,
            password=password,
            expected_permissions=FACULTY_PERMISSIONS,
        )
        denied = self.client.post(
            "/api/v1/admin/identity/provisioning/students",
            headers=scoped_headers,
            json={
                "email": "faculty.cannot.provision@example.invalid",
                "password": "Should-Never-Be-Allowed-2026",
                "student_code": "ST-DENIED",
                "full_name": "Must Be Denied",
            },
        )
        self.assertEqual(denied.status_code, 403, denied.text)
        with self.factory() as db:
            self.assertIsNotNone(db.get(User, user_id))
            self.assertIsNone(db.scalar(
                select(User).where(User.email == "faculty.cannot.provision@example.invalid")
            ))


if __name__ == "__main__":
    unittest.main()
