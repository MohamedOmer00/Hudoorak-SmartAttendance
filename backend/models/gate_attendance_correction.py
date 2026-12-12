"""Append-only correction records for gate-state reconciliation."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, Integer, String, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class GateAttendanceCorrection(Base):
    __tablename__ = "gate_attendance_corrections"

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_gate_corrections_branch_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "student_id"],
            ["students.organization_id", "students.branch_id", "students.id"],
            name="fk_gate_corrections_student_scope",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "previous_state IN ('INSIDE', 'OUTSIDE')",
            name="ck_gate_corrections_previous_state",
        ),
        CheckConstraint(
            "corrected_state IN ('INSIDE', 'OUTSIDE')",
            name="ck_gate_corrections_corrected_state",
        ),
        CheckConstraint(
            "length(reason) BETWEEN 1 AND 500",
            name="ck_gate_corrections_reason_length",
        ),
        CheckConstraint(
            "length(payload_digest) = 64",
            name="ck_gate_corrections_digest_length",
        ),
        Index(
            "ix_gate_corrections_scope_student_time",
            "organization_id", "branch_id", "student_id", "created_at",
        ),
    )

    correction_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[int] = mapped_column(Integer, nullable=False)
    student_id: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_state: Mapped[str] = mapped_column(String(10), nullable=False)
    corrected_state: Mapped[str] = mapped_column(String(10), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    payload_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
