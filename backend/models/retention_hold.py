"""Scoped legal holds for attendance/audit records."""
from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, Integer, String, Text, func, text,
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
            "length(reason) BETWEEN 1 AND 500",
            name="ck_retention_holds_reason_length",
        ),
        CheckConstraint(
            "(released_at IS NULL AND released_by IS NULL AND release_reason IS NULL) OR "
            "(released_at IS NOT NULL AND released_by IS NOT NULL AND release_reason IS NOT NULL)",
            name="ck_retention_holds_release_state",
        ),
        Index(
            "uq_retention_holds_one_active_target",
            "organization_id", "branch_id", "record_type", "record_id",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
        Index(
            "ix_retention_holds_scope_created",
            "organization_id", "branch_id", "placed_at",
        ),
    )

    hold_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    organization_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[int] = mapped_column(Integer, nullable=False)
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
