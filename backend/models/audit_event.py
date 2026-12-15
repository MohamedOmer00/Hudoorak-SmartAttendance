"""Shared audit evidence model in a dedicated PostgreSQL schema.

Database-level append-only privileges and off-site replication are deployment controls.
"""
from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index,
    Integer, JSON, String, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_audit_events_branch_scope",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "("
            "scope_type = 'PLATFORM' AND organization_id IS NULL AND branch_id IS NULL"
            ") OR ("
            "scope_type = 'ORGANIZATION' AND organization_id IS NOT NULL AND branch_id IS NULL"
            ") OR ("
            "scope_type = 'BRANCH' AND organization_id IS NOT NULL AND branch_id IS NOT NULL"
            ")",
            name="ck_audit_events_scope_consistency",
        ),
        Index(
            "ix_audit_events_scope_recorded",
            "scope_type", "organization_id", "branch_id", "recorded_at",
        ),
        Index("ix_audit_events_action_recorded", "action", "recorded_at"),
        Index("ix_audit_events_target", "target_type", "target_id"),
        {"schema": "audit"},
    )

    audit_event_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    scope_type: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'BRANCH'")
    )
    organization_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=True
    )
    branch_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actor_type: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    target_type: Mapped[str] = mapped_column(String(80), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    metadata_json: Mapped[dict[str, str]] = mapped_column(
        "metadata_json", JSON().with_variant(JSONB(), "postgresql"), nullable=False
    )
