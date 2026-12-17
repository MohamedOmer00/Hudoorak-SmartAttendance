"""SQLAlchemy persistence models for the global Hudoorak identity boundary.

These models describe persistence only. Authentication, lifecycle transitions,
contact normalization/verification, and authorization remain application services.
PostgreSQL is authoritative for the Membership scope exclusion constraint.
"""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    and_,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from backend.database import Base
from backend.models.branch import Branch
from backend.models.base import TimestampMixin

if TYPE_CHECKING:
    from backend.models.branch import Branch
    from backend.models.organization import Organization


_ID_TYPE = Uuid(as_uuid=True)


class User(TimestampMixin, Base):
    """One global Hudoorak account for one person."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'active', 'suspended', 'closed')",
            name="ck_users_status",
        ),
        CheckConstraint(
            "status != 'active' OR activated_at IS NOT NULL",
            name="ck_users_active_requires_activation",
        ),
        CheckConstraint(
            "(status = 'closed' AND closed_at IS NOT NULL) OR "
            "(status != 'closed' AND closed_at IS NULL)",
            name="ck_users_closed_timestamp",
        ),
    )

    id: Mapped[UUID] = mapped_column(_ID_TYPE, primary_key=True, default=uuid4)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default=text("'pending'")
    )
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    memberships: Mapped[list[Membership]] = relationship(
        "Membership", back_populates="user", foreign_keys="Membership.user_id"
    )
    sessions: Mapped[list[IdentitySession]] = relationship(
        "IdentitySession", back_populates="user", foreign_keys="IdentitySession.user_id"
    )
    contacts: Mapped[list[UserContact]] = relationship(
        "UserContact", back_populates="user", foreign_keys="UserContact.user_id"
    )


class Membership(TimestampMixin, Base):
    """A user's independent organization- or branch-scoped membership."""

    __tablename__ = "memberships"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_memberships_user",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_memberships_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_memberships_branch_same_organization",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("user_id", "id", name="uq_memberships_user_id_id"),
        CheckConstraint(
            "status IN ('active', 'suspended', 'ended')",
            name="ck_memberships_status",
        ),
        CheckConstraint(
            "(status = 'ended' AND ended_at IS NOT NULL) OR "
            "(status != 'ended' AND ended_at IS NULL)",
            name="ck_memberships_ended_timestamp",
        ),
        CheckConstraint(
            "(status = 'suspended' AND suspended_at IS NOT NULL) OR "
            "(status != 'suspended' AND suspended_at IS NULL)",
            name="ck_memberships_suspended_timestamp",
        ),
        Index("ix_memberships_user_status", "user_id", "status"),
        Index(
            "ix_memberships_org_branch_status",
            "organization_id",
            "branch_id",
            "status",
        ),
        ExcludeConstraint(
            ("user_id", "="),
            ("organization_id", "="),
            (
                text(
                    "int8range(branch_id::bigint, branch_id::bigint + 1, '[)')"
                ),
                "&&",
            ),
            name="excl_memberships_user_org_scope",
            using="gist",
            where=text("status IN ('active', 'suspended')"),
        ).ddl_if(dialect="postgresql"),
    )

    id: Mapped[UUID] = mapped_column(_ID_TYPE, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(_ID_TYPE, nullable=False)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    branch_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default=text("'active'")
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_reason: Mapped[str | None] = mapped_column(String(500))

    user: Mapped[User] = relationship(
        "User", back_populates="memberships", foreign_keys=[user_id]
    )
    organization: Mapped[Organization] = relationship(
        "Organization", foreign_keys=[organization_id]
    )
    # Read-only: organization_id participates in both the Organization FK and the
    # composite Branch FK. Services assign organization_id/branch_id explicitly.
    branch: Mapped[Branch | None] = relationship(
        "Branch",
        primaryjoin=lambda: and_(
            Membership.organization_id == Branch.organization_id,
            Membership.branch_id == Branch.id,
        ),
        foreign_keys=lambda: [Membership.organization_id, Membership.branch_id],
        viewonly=True,
    )


class IdentitySession(Base):
    """A revocable server-side session, independent for each client device."""

    __tablename__ = "identity_sessions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_identity_sessions_user",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["user_id", "active_membership_id"],
            ["memberships.user_id", "memberships.id"],
            name="fk_identity_sessions_selected_membership_same_user",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("credential_hash", name="uq_identity_sessions_credential_hash"),
        CheckConstraint(
            "context_version >= 1",
            name="ck_identity_sessions_context_version_positive",
        ),
        CheckConstraint(
            "assurance_context ~ '[^[:space:]]'",
            name="ck_identity_sessions_assurance_context_nonempty",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "length(credential_hash) = 32",
            name="ck_identity_sessions_credential_hash_sha256_length",
        ),
        CheckConstraint(
            "expires_at > created_at",
            name="ck_identity_sessions_expiry_after_creation",
        ),
        CheckConstraint(
            "(status = 'active' AND revoked_at IS NULL) OR "
            "(status = 'revoked' AND revoked_at IS NOT NULL)",
            name="ck_identity_sessions_revocation_state",
        ),
        CheckConstraint(
            "status IN ('active', 'revoked')",
            name="ck_identity_sessions_status",
        ),
        Index(
            "ix_identity_sessions_user_status_expiry",
            "user_id",
            "status",
            "expires_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(_ID_TYPE, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(_ID_TYPE, nullable=False)
    credential_hash: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    assurance_context: Mapped[str] = mapped_column(String(64), nullable=False)
    active_membership_id: Mapped[UUID | None] = mapped_column(_ID_TYPE, nullable=True)
    context_version: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=1, server_default=text("1")
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default=text("'active'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    device_summary: Mapped[str | None] = mapped_column(String(255))
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(
        "User", back_populates="sessions", foreign_keys=[user_id]
    )
    # The composite join guarantees the selected membership belongs to this User.
    # It is read-only to keep context changes inside the dedicated session service.
    membership: Mapped[Membership | None] = relationship(
        "Membership",
        primaryjoin=lambda: and_(
            IdentitySession.user_id == Membership.user_id,
            IdentitySession.active_membership_id == Membership.id,
        ),
        foreign_keys=lambda: [
            IdentitySession.user_id,
            IdentitySession.active_membership_id,
        ],
        viewonly=True,
    )


class UserContact(TimestampMixin, Base):
    """A normalized, verifiable email address or phone number owned by a User."""

    __tablename__ = "user_contacts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_user_contacts_user",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "channel IN ('email', 'phone')",
            name="ck_user_contacts_channel",
        ),
        CheckConstraint(
            "is_primary = false OR (verified_at IS NOT NULL AND retired_at IS NULL)",
            name="ck_user_contacts_primary_must_be_verified_current",
        ),
        Index(
            "uq_user_contacts_verified_email",
            "value_normalized",
            unique=True,
            postgresql_where=text(
                "channel = 'email' AND verified_at IS NOT NULL AND retired_at IS NULL"
            ),
            sqlite_where=text(
                "channel = 'email' AND verified_at IS NOT NULL AND retired_at IS NULL"
            ),
        ),
        Index(
            "uq_user_contacts_verified_phone",
            "value_normalized",
            unique=True,
            postgresql_where=text(
                "channel = 'phone' AND verified_at IS NOT NULL AND retired_at IS NULL"
            ),
            sqlite_where=text(
                "channel = 'phone' AND verified_at IS NOT NULL AND retired_at IS NULL"
            ),
        ),
        Index(
            "uq_user_contacts_primary_per_channel",
            "user_id",
            "channel",
            unique=True,
            postgresql_where=text(
                "is_primary = true AND verified_at IS NOT NULL AND retired_at IS NULL"
            ),
            sqlite_where=text(
                "is_primary = 1 AND verified_at IS NOT NULL AND retired_at IS NULL"
            ),
        ),
        Index("ix_user_contacts_user_channel", "user_id", "channel"),
    )

    id: Mapped[UUID] = mapped_column(_ID_TYPE, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(_ID_TYPE, nullable=False)
    channel: Mapped[str] = mapped_column(String(10), nullable=False)
    value_raw: Mapped[str] = mapped_column(String(320), nullable=False)
    value_normalized: Mapped[str] = mapped_column(String(320), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(
        "User", back_populates="contacts", foreign_keys=[user_id]
    )


__all__ = ["User", "Membership", "IdentitySession", "UserContact"]
