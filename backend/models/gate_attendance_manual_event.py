"""Staff-verified gate events, kept separately from device-originated events."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, Integer, String, Text, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class GateAttendanceManualEvent(Base):
    __tablename__ = "gate_attendance_manual_events"

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_gate_manual_events_branch_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "student_id"],
            ["students.organization_id", "students.branch_id", "students.id"],
            name="fk_gate_manual_events_student_scope",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "event_type IN ('ENTRY', 'EXIT')",
            name="ck_gate_manual_events_type",
        ),
        CheckConstraint(
            "verification_method IN ('UNIVERSITY_CARD', 'STUDENT_NUMBER')",
            name="ck_gate_manual_events_verification",
        ),
        CheckConstraint(
            "length(reason) BETWEEN 1 AND 500",
            name="ck_gate_manual_events_reason_length",
        ),
        CheckConstraint(
            "length(payload_digest) = 64",
            name="ck_gate_manual_events_digest_length",
        ),
        Index(
            "ix_gate_manual_events_scope_student_time",
            "organization_id", "branch_id", "student_id", "occurred_at",
        ),
    )

    manual_event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[int] = mapped_column(Integer, nullable=False)
    student_id: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(10), nullable=False)
    verification_method: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    payload_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
