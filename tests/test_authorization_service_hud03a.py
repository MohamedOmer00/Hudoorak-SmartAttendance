import unittest
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.database import Base
from backend.models.user import User
from backend.models.organization import Organization
from backend.models.branch import Branch
from backend.models.membership import Membership
from backend.models.role import Role
from backend.models.membership_role import MembershipRole
from backend.models.permission import Permission
from backend.models.role_permission import RolePermission

from backend.modules.authorization.application.authorization_service import (
    resolve_permissions,
    has_permission,
    require_permission,
    PermissionDeniedError,
)


class AuthorizationServiceTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")

        cls.tables = [
            User.__table__,
            Organization.__table__,
            Branch.__table__,
            Membership.__table__,
            Role.__table__,
            MembershipRole.__table__,
            Permission.__table__,
            RolePermission.__table__,
        ]

        Base.metadata.create_all(
            cls.engine,
            tables=cls.tables,
        )

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        self.connection = self.engine.connect()
        self.transaction = self.connection.begin()
        self.db = Session(bind=self.connection)

        self.user = User(
            email="auth-user@example.com",
            password_hash="test-hash",
            is_active=True,
        )

        self.other_user = User(
            email="other-user@example.com",
            password_hash="test-hash",
            is_active=True,
        )

        self.org1 = Organization(
            name="Organization One",
            code="AUTH_ORG1",
            status="active",
        )

        self.org2 = Organization(
            name="Organization Two",
            code="AUTH_ORG2",
            status="active",
        )

        self.db.add_all([
            self.user,
            self.other_user,
            self.org1,
            self.org2,
        ])
        self.db.flush()

        self.branch1 = Branch(
            organization_id=self.org1.id,
            name="Branch One",
            code="AUTH_BR1",
            status="active",
        )

        self.branch1b = Branch(
            organization_id=self.org1.id,
            name="Branch One B",
            code="AUTH_BR1B",
            status="active",
        )

        self.branch2 = Branch(
            organization_id=self.org2.id,
            name="Branch Two",
            code="AUTH_BR2",
            status="active",
        )

        self.db.add_all([
            self.branch1,
            self.branch1b,
            self.branch2,
        ])
        self.db.flush()

        self.membership = Membership(
            user_id=self.user.id,
            organization_id=self.org1.id,
            status="active",
        )

        self.other_membership = Membership(
            user_id=self.other_user.id,
            organization_id=self.org2.id,
            status="active",
        )

        self.db.add_all([
            self.membership,
            self.other_membership,
        ])
        self.db.flush()

        self.permission = Permission(
            code="attendance.read",
            name="Read attendance",
        )

        self.branch_permission = Permission(
            code="attendance.branch.manage",
            name="Manage branch attendance",
        )

        self.db.add_all([
            self.permission,
            self.branch_permission,
        ])
        self.db.flush()

        self.org_role = Role(
            organization_id=self.org1.id,
            code="auth_org_role",
            name="Organization Role",
            is_system=False,
            is_active=True,
        )

        self.branch_role = Role(
            organization_id=self.org1.id,
            code="auth_branch_role",
            name="Branch Role",
            is_system=False,
            is_active=True,
        )

        self.global_role = Role(
            organization_id=None,
            code="auth_global_role",
            name="Global Role",
            is_system=True,
            is_active=True,
        )

        self.db.add_all([
            self.org_role,
            self.branch_role,
            self.global_role,
        ])
        self.db.flush()

        self.db.add_all([
            RolePermission(
                role_id=self.org_role.id,
                permission_id=self.permission.id,
            ),
            RolePermission(
                role_id=self.branch_role.id,
                permission_id=self.branch_permission.id,
            ),
            RolePermission(
                role_id=self.global_role.id,
                permission_id=self.permission.id,
            ),
        ])
        self.db.flush()

    def tearDown(self):
        self.db.close()

        if self.transaction.is_active:
            self.transaction.rollback()

        self.connection.close()

    def test_organization_role_grants_permission(self):
        self.db.add(
            MembershipRole(
                membership_id=self.membership.id,
                organization_id=self.org1.id,
                role_id=self.org_role.id,
            )
        )
        self.db.flush()

        self.assertTrue(
            has_permission(
                self.db,
                self.user.id,
                self.org1.id,
                self.branch1.id,
                "attendance.read",
            )
        )

        self.assertTrue(
            has_permission(
                self.db,
                self.user.id,
                self.org1.id,
                self.branch1b.id,
                "attendance.read",
            )
        )

    def test_branch_role_does_not_apply_to_another_branch(self):
        self.db.add(
            MembershipRole(
                membership_id=self.membership.id,
                organization_id=self.org1.id,
                role_id=self.branch_role.id,
                branch_id=self.branch1.id,
            )
        )
        self.db.flush()

        self.assertTrue(
            has_permission(
                self.db,
                self.user.id,
                self.org1.id,
                self.branch1.id,
                "attendance.branch.manage",
            )
        )

        self.assertFalse(
            has_permission(
                self.db,
                self.user.id,
                self.org1.id,
                self.branch1b.id,
                "attendance.branch.manage",
            )
        )

    def test_global_role_is_scoped_to_membership_organization(self):
        self.db.add(
            MembershipRole(
                membership_id=self.membership.id,
                organization_id=self.org1.id,
                role_id=self.global_role.id,
            )
        )
        self.db.flush()

        self.assertTrue(
            has_permission(
                self.db,
                self.user.id,
                self.org1.id,
                self.branch1.id,
                "attendance.read",
            )
        )

        self.assertFalse(
            has_permission(
                self.db,
                self.user.id,
                self.org2.id,
                self.branch2.id,
                "attendance.read",
            )
        )

    def test_revoked_assignment_grants_nothing(self):
        self.db.add(
            MembershipRole(
                membership_id=self.membership.id,
                organization_id=self.org1.id,
                role_id=self.org_role.id,
                revoked_at=datetime.now(timezone.utc),
            )
        )
        self.db.flush()

        self.assertFalse(
            has_permission(
                self.db,
                self.user.id,
                self.org1.id,
                self.branch1.id,
                "attendance.read",
            )
        )

    def test_expired_assignment_grants_nothing(self):
        self.db.add(
            MembershipRole(
                membership_id=self.membership.id,
                organization_id=self.org1.id,
                role_id=self.org_role.id,
                expires_at=datetime.now(timezone.utc) - timedelta(days=1),
            )
        )
        self.db.flush()

        self.assertFalse(
            has_permission(
                self.db,
                self.user.id,
                self.org1.id,
                self.branch1.id,
                "attendance.read",
            )
        )

    def test_expired_membership_grants_nothing(self):
        self.membership.expires_at = (
            datetime.now(timezone.utc) - timedelta(days=1)
        )

        self.db.add(
            MembershipRole(
                membership_id=self.membership.id,
                organization_id=self.org1.id,
                role_id=self.org_role.id,
            )
        )
        self.db.flush()

        self.assertEqual(
            resolve_permissions(
                self.db,
                self.user.id,
                self.org1.id,
                self.branch1.id,
            ),
            frozenset(),
        )

    def test_suspended_membership_grants_nothing(self):
        self.membership.status = "suspended"

        self.db.add(
            MembershipRole(
                membership_id=self.membership.id,
                organization_id=self.org1.id,
                role_id=self.org_role.id,
            )
        )
        self.db.flush()

        self.assertFalse(
            has_permission(
                self.db,
                self.user.id,
                self.org1.id,
                self.branch1.id,
                "attendance.read",
            )
        )

    def test_inactive_user_grants_nothing(self):
        self.user.is_active = False

        self.db.add(
            MembershipRole(
                membership_id=self.membership.id,
                organization_id=self.org1.id,
                role_id=self.org_role.id,
            )
        )
        self.db.flush()

        self.assertEqual(
            resolve_permissions(
                self.db,
                self.user.id,
                self.org1.id,
                self.branch1.id,
            ),
            frozenset(),
        )

    def test_inactive_role_grants_nothing(self):
        self.org_role.is_active = False

        self.db.add(
            MembershipRole(
                membership_id=self.membership.id,
                organization_id=self.org1.id,
                role_id=self.org_role.id,
            )
        )
        self.db.flush()

        self.assertFalse(
            has_permission(
                self.db,
                self.user.id,
                self.org1.id,
                self.branch1.id,
                "attendance.read",
            )
        )

    def test_wrong_organization_branch_grants_nothing(self):
        self.db.add(
            MembershipRole(
                membership_id=self.membership.id,
                organization_id=self.org1.id,
                role_id=self.org_role.id,
            )
        )
        self.db.flush()

        self.assertEqual(
            resolve_permissions(
                self.db,
                self.user.id,
                self.org1.id,
                self.branch2.id,
            ),
            frozenset(),
        )

    def test_missing_permission_is_denied(self):
        with self.assertRaises(PermissionDeniedError):
            require_permission(
                self.db,
                self.user.id,
                self.org1.id,
                self.branch1.id,
                "system.superadmin",
            )

    def test_permission_resolver_returns_frozenset(self):
        self.db.add(
            MembershipRole(
                membership_id=self.membership.id,
                organization_id=self.org1.id,
                role_id=self.org_role.id,
            )
        )
        self.db.flush()

        result = resolve_permissions(
            self.db,
            self.user.id,
            self.org1.id,
            self.branch1.id,
        )

        self.assertIsInstance(result, frozenset)
        self.assertIn("attendance.read", result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
