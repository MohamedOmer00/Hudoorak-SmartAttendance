import unittest

from sqlalchemy import create_engine, select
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

from backend.modules.memberships.application.membership_service import (
    create_membership,
    change_membership_status,
    MembershipConflictError,
    MembershipNotFoundError,
    MembershipValidationError,
)

from backend.modules.authorization.application.role_assignment_service import (
    grant_role as grant_role_service,
    revoke_role as revoke_role_service,
    RoleAssignmentConflictError,
    RoleAssignmentNotFoundError,
    RoleAssignmentValidationError,
)
from backend.modules.authorization.application.authorization_service import PermissionDeniedError


class MembershipRoleServicesTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        cls.tables = [
            User.__table__,
            Organization.__table__,
            Branch.__table__,
            Membership.__table__,
            Role.__table__,
            Permission.__table__,
            RolePermission.__table__,
            MembershipRole.__table__,
        ]
        Base.metadata.create_all(cls.engine, tables=cls.tables)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        self.connection = self.engine.connect()
        self.transaction = self.connection.begin()
        self.db = Session(bind=self.connection)

        self.user1 = User(
            email="user1@example.com",
            password_hash="test-hash",
            is_active=True,
        )
        self.user2 = User(
            email="user2@example.com",
            password_hash="test-hash",
            is_active=True,
        )
        self.grantor = User(
            email="admin@example.com",
            password_hash="test-hash",
            is_active=True,
        )

        self.org1 = Organization(
            name="Organization One",
            code="ORG1",
            status="active",
        )
        self.org2 = Organization(
            name="Organization Two",
            code="ORG2",
            status="active",
        )

        self.db.add_all([
            self.user1,
            self.user2,
            self.grantor,
            self.org1,
            self.org2,
        ])
        self.db.flush()

        self.branch1 = Branch(
            organization_id=self.org1.id,
            name="Branch One",
            code="BR1",
            status="active",
        )
        self.branch2 = Branch(
            organization_id=self.org2.id,
            name="Branch Two",
            code="BR2",
            status="active",
        )

        self.db.add_all([self.branch1, self.branch2])
        self.db.flush()

        self.membership1 = create_membership(
            self.db,
            self.user1.id,
            self.org1.id,
            status="active",
        )
        self.membership2 = create_membership(
            self.db,
            self.user2.id,
            self.org2.id,
            status="active",
        )

        self.org_role1 = Role(
            organization_id=self.org1.id,
            code="org_admin",
            name="Organization Admin",
            is_system=False,
            is_active=True,
        )
        self.org_role2 = Role(
            organization_id=self.org2.id,
            code="org_admin",
            name="Organization Admin",
            is_system=False,
            is_active=True,
        )
        self.global_role = Role(
            organization_id=None,
            code="student_global",
            name="Student",
            is_system=True,
            is_active=True,
        )

        self.db.add_all([
            self.org_role1,
            self.org_role2,
            self.global_role,
        ])
        self.db.flush()

        # The current role service requires a real, active actor with
        # organization-wide roles.assign permission for organization grants.
        self.grantor_membership = create_membership(
            self.db,
            self.grantor.id,
            self.org1.id,
            status="active",
        )
        assign_permission = Permission(
            code="roles.assign",
            name="Assign membership roles",
        )
        admin_role = Role(
            organization_id=self.org1.id,
            code="test_role_assigner",
            name="Test Role Assigner",
            is_system=False,
            is_active=True,
        )
        self.db.add_all([assign_permission, admin_role])
        self.db.flush()
        self.db.add(RolePermission(
            role_id=admin_role.id,
            permission_id=assign_permission.id,
        ))
        self.db.add(MembershipRole(
            membership_id=self.grantor_membership.id,
            organization_id=self.org1.id,
            role_id=admin_role.id,
            branch_id=None,
            granted_by=self.grantor.id,
        ))
        self.db.flush()

    def _grant_role(self, membership_id, role_id, branch_id=None, **_ignored):
        return grant_role_service(
            self.db,
            membership_id=membership_id,
            role_id=role_id,
            branch_id=branch_id,
            granted_by=self.grantor.id,
            actor_user_id=self.grantor.id,
            organization_id=self.org1.id,
            actor_branch_id=self.branch1.id,
        )

    def _revoke_role(self, assignment_id):
        return revoke_role_service(
            self.db,
            assignment_id,
            actor_user_id=self.grantor.id,
            organization_id=self.org1.id,
            actor_branch_id=self.branch1.id,
        )

    def tearDown(self):
        self.db.close()
        if self.transaction.is_active:
            self.transaction.rollback()
        self.connection.close()

    def test_create_membership(self):
        membership = create_membership(
            self.db,
            self.user2.id,
            self.org1.id,
        )
        self.assertEqual(membership.status, "pending")
        self.assertEqual(membership.organization_id, self.org1.id)

    def test_duplicate_membership_rejected(self):
        with self.assertRaises(MembershipConflictError):
            create_membership(
                self.db,
                self.user1.id,
                self.org1.id,
            )

    def test_user_can_have_memberships_in_different_organizations(self):
        membership = create_membership(
            self.db,
            self.user1.id,
            self.org2.id,
        )
        self.assertEqual(membership.organization_id, self.org2.id)

    def test_missing_user_rejected(self):
        with self.assertRaises(MembershipNotFoundError):
            create_membership(self.db, 999999, self.org1.id)

    def test_invalid_membership_status_rejected(self):
        with self.assertRaises(MembershipValidationError):
            create_membership(
                self.db,
                self.user2.id,
                self.org1.id,
                status="administrator",
            )

    def test_activate_and_revoke_membership(self):
        membership = create_membership(
            self.db,
            self.user2.id,
            self.org1.id,
        )
        changed = change_membership_status(
            self.db,
            membership.id,
            "active",
        )
        self.assertIsNotNone(changed.joined_at)

        revoked = change_membership_status(
            self.db,
            membership.id,
            "revoked",
        )
        self.assertEqual(revoked.status, "revoked")

        with self.assertRaises(MembershipValidationError):
            change_membership_status(
                self.db,
                membership.id,
                "active",
            )

    def test_assign_organization_role(self):
        assignment = self._grant_role(self.membership1.id,
            self.org_role1.id,
            granted_by=self.grantor.id,
        )
        self.assertEqual(
            assignment.organization_id,
            self.org1.id,
        )

    def test_cross_organization_role_rejected(self):
        with self.assertRaises(RoleAssignmentValidationError):
            self._grant_role(self.membership1.id,
                self.org_role2.id,
            )

    def test_global_role_allowed(self):
        assignment = self._grant_role(self.membership1.id,
            self.global_role.id,
        )
        self.assertEqual(assignment.role_id, self.global_role.id)

    def test_cross_organization_branch_rejected(self):
        # Cross-branch grants are rejected at the actor-scope boundary.
        with self.assertRaises(PermissionDeniedError):
            self._grant_role(
                self.membership1.id,
                self.org_role1.id,
                branch_id=self.branch2.id,
            )

    def test_branch_from_same_organization_allowed(self):
        assignment = self._grant_role(self.membership1.id,
            self.org_role1.id,
            branch_id=self.branch1.id,
        )
        self.assertEqual(assignment.branch_id, self.branch1.id)

    def test_duplicate_active_assignment_rejected(self):
        self._grant_role(self.membership1.id,
            self.org_role1.id,
        )

        with self.assertRaises(RoleAssignmentConflictError):
            self._grant_role(self.membership1.id,
                self.org_role1.id,
            )

    def test_revocation_allows_reassignment(self):
        first = self._grant_role(self.membership1.id,
            self.org_role1.id,
        )

        self._revoke_role(first.id)

        second = self._grant_role(self.membership1.id,
            self.org_role1.id,
        )

        self.assertNotEqual(first.id, second.id)
        self.assertIsNotNone(first.revoked_at)

    def test_inactive_membership_cannot_receive_role(self):
        pending = create_membership(
            self.db,
            self.user2.id,
            self.org1.id,
            status="pending",
        )

        with self.assertRaises(RoleAssignmentValidationError):
            self._grant_role(pending.id,
                self.org_role1.id,
            )

    def test_inactive_role_cannot_be_assigned(self):
        self.org_role1.is_active = False
        self.db.flush()

        with self.assertRaises(RoleAssignmentValidationError):
            self._grant_role(self.membership1.id,
                self.org_role1.id,
            )

    def test_missing_assignment_rejected_on_revoke(self):
        with self.assertRaises(RoleAssignmentNotFoundError):
            self._revoke_role(999999)


if __name__ == "__main__":
    unittest.main(verbosity=2)
