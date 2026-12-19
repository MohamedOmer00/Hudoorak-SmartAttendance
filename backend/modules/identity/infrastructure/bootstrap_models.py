"""SQLAlchemy mappings for the canonical PostgreSQL Bootstrap identity schema.

These mappings intentionally target the disposable Bootstrap contract in
`tests/fixtures/unified_identity_bootstrap_rbac_postgres.sql`. They are not an
Alembic production migration and do not replace the existing attendance prototype
models in the public schema.
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class TenantOrganization(Base):
    """Minimal tenant parent row required by identity Bootstrap."""

    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'inactive', 'suspended')",
            name="ck_identity_trial_organization_status",
        ),
        {"schema": "tenant"},
    )

    organization_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String, nullable=False)


class TenantBranch(Base):
    """Minimal branch row; the composite key enforces organization ownership."""

    __tablename__ = "branches"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id"],
            ["tenant.organizations.organization_id"],
            name="fk_identity_trial_branch_organization",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "organization_id",
            "id",
            name="uq_identity_trial_branch_org_pair",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive', 'suspended')",
            name="ck_identity_trial_branch_status",
        ),
        {"schema": "tenant"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)


class IdentityUser(Base):
    """Global account row consumed by the PostgreSQL session Bootstrap."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "account_state IN ('pending', 'active', 'suspended', 'disabled')",
            name="ck_bootstrap_identity_user_state",
        ),
        CheckConstraint(
            "credential_version > 0",
            name="ck_bootstrap_identity_user_credential_version",
        ),
        {"schema": "identity"},
    )

    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    account_state: Mapped[str] = mapped_column(String, nullable=False)
    credential_version: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("1")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IdentityMembership(Base):
    """One immutable User-to-Organization/Branch relationship."""

    __tablename__ = "memberships"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id"],
            ["identity.users.user_id"],
            name="fk_identity_membership_user",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["tenant.organizations.organization_id"],
            name="fk_identity_membership_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["tenant.branches.organization_id", "tenant.branches.id"],
            name="fk_identity_membership_branch_org",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "user_id",
            "membership_id",
            name="uq_identity_membership_user_pair",
        ),
        CheckConstraint(
            "scope_type IN ('organization', 'branch')",
            name="ck_identity_membership_scope_type",
        ),
        CheckConstraint(
            "membership_state IN ('pending', 'active', 'suspended', 'ended')",
            name="ck_identity_membership_state",
        ),
        CheckConstraint(
            "(scope_type = 'organization' AND branch_id IS NULL) OR "
            "(scope_type = 'branch' AND branch_id IS NOT NULL)",
            name="ck_identity_membership_scope_shape",
        ),
        CheckConstraint(
            "(membership_state = 'ended' AND ended_at IS NOT NULL) OR "
            "(membership_state <> 'ended' AND ended_at IS NULL)",
            name="ck_identity_membership_ended_timestamp",
        ),
        {"schema": "identity"},
    )

    membership_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    scope_type: Mapped[str] = mapped_column(String, nullable=False)
    branch_id: Mapped[int | None] = mapped_column(Integer)
    membership_state: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IdentitySession(Base):
    """Opaque session verifier and selected-context lifecycle for Bootstrap."""

    __tablename__ = "sessions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id"],
            ["identity.users.user_id"],
            name="fk_identity_session_user",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["user_id", "selected_membership_id"],
            ["identity.memberships.user_id", "identity.memberships.membership_id"],
            name="fk_identity_session_user_membership",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "session_secret_digest",
            name="uq_identity_session_secret_digest",
        ),
        CheckConstraint(
            "octet_length(session_secret_digest) = 32",
            name="ck_identity_session_secret_digest_length",
        ),
        CheckConstraint(
            "octet_length(csrf_token_digest) = 32",
            name="ck_identity_session_csrf_digest_length",
        ),
        CheckConstraint(
            "credential_version > 0",
            name="ck_identity_session_credential_version",
        ),
        CheckConstraint(
            "selected_context_kind IN ('none', 'tenant_membership', 'platform')",
            name="ck_identity_session_context_kind",
        ),
        CheckConstraint(
            "(selected_context_kind = 'tenant_membership' AND selected_membership_id IS NOT NULL) "
            "OR (selected_context_kind IN ('none', 'platform') AND selected_membership_id IS NULL)",
            name="ck_identity_session_context_shape",
        ),
        CheckConstraint(
            "context_version >= 0",
            name="ck_identity_session_context_version",
        ),
        CheckConstraint(
            "secret_version > 0",
            name="ck_identity_session_secret_version",
        ),
        CheckConstraint(
            "issued_at < absolute_expires_at AND idle_expires_at <= absolute_expires_at",
            name="ck_identity_session_expiry",
        ),
        CheckConstraint(
            "(revoked_at IS NULL AND revocation_reason IS NULL) OR "
            "(revoked_at IS NOT NULL AND revocation_reason IS NOT NULL)",
            name="ck_identity_session_revocation_pair",
        ),
        {"schema": "identity"},
    )

    session_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    session_secret_digest: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    csrf_token_digest: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    credential_version: Mapped[int] = mapped_column(BigInteger, nullable=False)
    selected_context_kind: Mapped[str] = mapped_column(String, nullable=False)
    selected_membership_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    context_version: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0")
    )
    session_policy_version: Mapped[str] = mapped_column(String, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    idle_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    absolute_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_reauthenticated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_secret_rotated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    secret_version: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("1")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revocation_reason: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


__all__ = [
    "TenantOrganization",
    "TenantBranch",
    "IdentityUser",
    "IdentityMembership",
    "IdentitySession",
]
