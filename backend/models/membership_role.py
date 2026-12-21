from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


class MembershipRole(Base):
    """
    Role assignment to a membership.

    branch_id = NULL means organization-wide scope.
    A non-null branch_id means branch-specific scope.
    """

    __tablename__ = "membership_roles"

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "membership_id"],
            ["memberships.organization_id", "memberships.id"],
            name="fk_membership_roles_membership_scope",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_membership_roles_branch_scope",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "id",
            "organization_id",
            name="uq_membership_roles_id_org",
        ),
        Index(
            "uq_membership_roles_active_org",
            "membership_id",
            "role_id",
            unique=True,
            sqlite_where=text(
                "branch_id IS NULL AND revoked_at IS NULL"
            ),
            postgresql_where=text(
                "branch_id IS NULL AND revoked_at IS NULL"
            ),
        ),
        Index(
            "uq_membership_roles_active_branch",
            "membership_id",
            "role_id",
            "branch_id",
            unique=True,
            sqlite_where=text(
                "branch_id IS NOT NULL AND revoked_at IS NULL"
            ),
            postgresql_where=text(
                "branch_id IS NOT NULL AND revoked_at IS NULL"
            ),
        ),
        Index(
            "ix_membership_roles_organization",
            "organization_id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    membership_id: Mapped[int] = mapped_column(nullable=False)

    organization_id: Mapped[int] = mapped_column(nullable=False)

    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=False,
    )

    branch_id: Mapped[int | None] = mapped_column(nullable=True)

    granted_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )

    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    membership = relationship(
        "Membership",
        back_populates="membership_roles",
        foreign_keys=[membership_id],
    )

    role = relationship("Role")

    branch = relationship("Branch")

    grantor = relationship("User")
