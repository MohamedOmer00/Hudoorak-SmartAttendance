"""PostgreSQL persistence models for institution gate attendance."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index,
    BigInteger, Integer, String, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class GateAttendanceEvent(Base):
    """Accepted event ledger row; DB append-only privileges are a deployment control."""

    __tablename__ = "gate_attendance_events"

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_gate_events_branch_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "student_id"],
            ["students.organization_id", "students.branch_id", "students.id"],
            name="fk_gate_events_student_scope",
            ondelete="RESTRICT",
        ),
        CheckConstraint("event_type IN ('ENTRY', 'EXIT')", name="ck_gate_events_type"),
        CheckConstraint("device_sequence > 0", name="ck_gate_events_sequence_positive"),
        CheckConstraint("length(event_id) BETWEEN 1 AND 64", name="ck_gate_events_event_id_length"),
        CheckConstraint("length(payload_digest) = 64", name="ck_gate_events_digest_length"),
        Index(
            "ix_gate_events_scope_student_time",
            "organization_id", "branch_id", "student_id", "occurred_at",
        ),
        Index("ix_gate_events_device_time", "device_id", "occurred_at"),
    )

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[int] = mapped_column(Integer, nullable=False)
    student_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # Device and attendance-point registries are a separate approved work item.
    device_id: Mapped[str] = mapped_column(String(128), nullable=False)
    attendance_point_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(10), nullable=False)
    device_sequence: Mapped[int] = mapped_column(BigInteger, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    payload_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class GateAttendanceState(Base):
    """Locked current-state projection; the event ledger remains authoritative."""

    __tablename__ = "gate_attendance_states"

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_gate_states_branch_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "student_id"],
            ["students.organization_id", "students.branch_id", "students.id"],
            name="fk_gate_states_student_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["last_event_id"], ["gate_attendance_events.event_id"],
            name="fk_gate_states_last_event",
            deferrable=True, initially="DEFERRED", ondelete="RESTRICT",
        ),
        CheckConstraint("state IN ('INSIDE', 'OUTSIDE')", name="ck_gate_states_value"),
    )

    organization_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    branch_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    state: Mapped[str] = mapped_column(
        String(10), nullable=False, server_default="OUTSIDE"
    )
    last_event_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_event_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False,
    )
