"""create HUD-03-A accounts, memberships, authorization, and sessions

Revision ID: 20261221_hud03a_accounts
Revises: 20261221_bio_attestation
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261221_hud03a_accounts"
down_revision: Union[str, Sequence[str], None] = "20261221_bio_attestation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("phone_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint(
            "email IS NOT NULL OR phone IS NOT NULL",
            name="ck_users_email_or_phone_required",
        ),
    )
    op.create_index("uq_users_email", "users", ["email"], unique=True)
    op.create_index("uq_users_phone", "users", ["phone"], unique=True)
    op.create_index("ix_users_active", "users", ["is_active"], unique=False)

    op.create_table(
        "memberships",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'active', 'suspended', 'revoked')",
            name="ck_memberships_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("user_id", "organization_id", name="uq_memberships_user_organization"),
        sa.UniqueConstraint("organization_id", "id", name="uq_memberships_org_id_id"),
    )
    op.create_index(
        "ix_memberships_org_status",
        "memberships",
        ["organization_id", "status"],
        unique=False,
    )

    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=True),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_system", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint(
            "(organization_id IS NULL AND is_system) "
            "OR (organization_id IS NOT NULL AND NOT is_system)",
            name="ck_roles_system_scope",
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("organization_id", "id", name="uq_roles_org_id_id"),
    )
    op.create_index(
        "uq_roles_global_code",
        "roles",
        ["code"],
        unique=True,
        sqlite_where=sa.text("organization_id IS NULL"),
        postgresql_where=sa.text("organization_id IS NULL"),
    )
    op.create_index(
        "uq_roles_org_code",
        "roles",
        ["organization_id", "code"],
        unique=True,
        sqlite_where=sa.text("organization_id IS NOT NULL"),
        postgresql_where=sa.text("organization_id IS NOT NULL"),
    )
    op.create_index("ix_roles_organization", "roles", ["organization_id"], unique=False)

    op.create_table(
        "permissions",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("code", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.UniqueConstraint("code", name="uq_permissions_code"),
    )

    op.create_table(
        "role_permissions",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("role_id", "permission_id", name="uq_role_permissions_role_permission"),
    )

    op.create_table(
        "membership_roles",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("membership_id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("granted_by", sa.Integer(), nullable=True),
        sa.Column("granted_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["organization_id", "membership_id"],
            ["memberships.organization_id", "memberships.id"],
            name="fk_membership_roles_membership_scope",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_membership_roles_branch_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["granted_by"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("id", "organization_id", name="uq_membership_roles_id_org"),
    )
    op.create_index(
        "uq_membership_roles_active_org",
        "membership_roles",
        ["membership_id", "role_id"],
        unique=True,
        sqlite_where=sa.text("branch_id IS NULL AND revoked_at IS NULL"),
        postgresql_where=sa.text("branch_id IS NULL AND revoked_at IS NULL"),
    )
    op.create_index(
        "uq_membership_roles_active_branch",
        "membership_roles",
        ["membership_id", "role_id", "branch_id"],
        unique=True,
        sqlite_where=sa.text("branch_id IS NOT NULL AND revoked_at IS NULL"),
        postgresql_where=sa.text("branch_id IS NOT NULL AND revoked_at IS NULL"),
    )
    op.create_index(
        "ix_membership_roles_organization",
        "membership_roles",
        ["organization_id"],
        unique=False,
    )

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("token_hash", name="uq_user_sessions_token_hash"),
    )
    op.create_index(
        "ix_user_sessions_user_expiry",
        "user_sessions",
        ["user_id", "expires_at"],
        unique=False,
    )

    # Register the permission codes consumed by the attendance administration API.
    permissions = sa.table(
        "permissions",
        sa.column("code", sa.String(length=120)),
        sa.column("name", sa.String(length=150)),
        sa.column("description", sa.Text()),
    )
    op.bulk_insert(
        permissions,
        [
            {
                "code": "attendance.points.manage",
                "name": "Manage attendance points",
                "description": "Create and manage attendance points within an authorized branch.",
            },
            {
                "code": "attendance.devices.manage",
                "name": "Manage attendance devices",
                "description": "Issue, rotate, and revoke attendance device credentials.",
            },
            {
                "code": "retention.holds.manage",
                "name": "Manage retention holds",
                "description": "Place and release records-retention holds within an authorized scope.",
            },
            {
                "code": "attendance.gate.correct",
                "name": "Correct gate attendance state",
                "description": "Correct a student's gate attendance state with an audited reason.",
            },
            {
                "code": "attendance.gate.manual",
                "name": "Record manual gate attendance",
                "description": "Record a manually verified gate entry or exit.",
            },
            {
                "code": "roles.assign",
                "name": "Assign membership roles",
                "description": "Grant or revoke roles for memberships within an authorized organization and branch scope.",
            },
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_user_sessions_user_expiry", table_name="user_sessions")
    op.drop_table("user_sessions")

    op.drop_index("ix_membership_roles_organization", table_name="membership_roles")
    op.drop_index("uq_membership_roles_active_branch", table_name="membership_roles")
    op.drop_index("uq_membership_roles_active_org", table_name="membership_roles")
    op.drop_table("membership_roles")

    op.drop_table("role_permissions")
    op.drop_table("permissions")

    op.drop_index("ix_roles_organization", table_name="roles")
    op.drop_index("uq_roles_org_code", table_name="roles")
    op.drop_index("uq_roles_global_code", table_name="roles")
    op.drop_table("roles")

    op.drop_index("ix_memberships_org_status", table_name="memberships")
    op.drop_table("memberships")

    op.drop_index("ix_users_active", table_name="users")
    op.drop_index("uq_users_phone", table_name="users")
    op.drop_index("uq_users_email", table_name="users")
    op.drop_table("users")
