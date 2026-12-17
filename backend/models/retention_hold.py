"""Scoped legal holds for attendance/audit records."""
from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, Integer, String, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class RetentionHold(Base):
    __tablename__ = "retention_holds"

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_retention_holds_branch_scope",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "record_type IN ('GATE_EVENT', 'GATE_MANUAL_EVENT', 'GATE_CORRECTION', 'AUDIT_EVENT')",
            name="ck_retention_holds_record_type",
        ),
        CheckConstraint(
            "("
            "scope_type = 'BRANCH' AND organization_id IS NOT NULL AND branch_id IS NOT NULL "
            "AND record_type IN ('GATE_EVENT', 'GATE_MANUAL_EVENT', 'GATE_CORRECTION', 'AUDIT_EVENT')"
            ") OR ("
            "scope_type = 'ORGANIZATION' AND organization_id IS NOT NULL AND branch_id IS NULL "
            "AND record_type = 'AUDIT_EVENT'"
            ") OR ("
            "scope_type = 'PLATFORM' AND organization_id IS NULL AND branch_id IS NULL "
            "AND record_type = 'AUDIT_EVENT'"
            ")",
            name="ck_retention_holds_scope_consistency",
        ),
        CheckConstraint(
            "length(reason) BETWEEN 1 AND 500",
            name="ck_retention_holds_reason_length",
        ),
        CheckConstraint(
            "(released_at IS NULL AND released_by IS NULL AND release_reason IS NULL) OR "
            "(released_at IS NOT NULL AND released_by IS NOT NULL AND release_reason IS NOT NULL)",
            name="ck_retention_holds_release_state",
        ),
        Index(
            "uq_retention_holds_branch_active_target",
            "organization_id", "branch_id", "record_type", "record_id",
            unique=True,
            postgresql_where=text("released_at IS NULL AND scope_type = 'BRANCH'"),
        ),
        Index(
            "uq_retention_holds_organization_active_target",
            "organization_id", "record_type", "record_id",
            unique=True,
            postgresql_where=text("released_at IS NULL AND scope_type = 'ORGANIZATION'"),
        ),
        Index(
            "uq_retention_holds_platform_active_target",
            "record_type", "record_id",
            unique=True,
            postgresql_where=text("released_at IS NULL AND scope_type = 'PLATFORM'"),
        ),
        Index(
            "ix_retention_holds_scope_created",
            "scope_type", "organization_id", "branch_id", "placed_at",
        ),
    )

    hold_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    scope_type: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'BRANCH'")
    )
    organization_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=True
    )
    branch_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    record_type: Mapped[str] = mapped_column(String(32), nullable=False)
    record_id: Mapped[str] = mapped_column(String(128), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    placed_by: Mapped[str] = mapped_column(String(128), nullable=False)
    placed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    released_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    release_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
