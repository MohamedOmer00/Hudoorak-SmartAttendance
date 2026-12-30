"""Lecture attendance correction requests and append-only audit events."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class LectureAttendanceCorrectionRequest(Base):
    __tablename__ = "lecture_attendance_correction_requests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_lecture_attendance_correction_branch_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "academic_term_id", "lecture_session_id"],
            [
                "lecture_sessions.organization_id",
                "lecture_sessions.branch_id",
                "lecture_sessions.academic_term_id",
                "lecture_sessions.id",
            ],
            name="fk_lecture_attendance_correction_session_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "branch_id",
                "academic_term_id",
                "student_term_enrollment_id",
            ],
            [
                "student_term_enrollments.organization_id",
                "student_term_enrollments.branch_id",
                "student_term_enrollments.academic_term_id",
                "student_term_enrollments.id",
            ],
            name="fk_lecture_attendance_correction_enrollment_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["original_attendance_id"],
            ["lecture_attendance.id"],
            name="fk_lecture_attendance_correction_original_attendance",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_lecture_attendance_correction_organization",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "previous_status IN ('present', 'late', 'excused', 'absent')",
            name="ck_lecture_attendance_correction_previous_status",
        ),
        CheckConstraint(
            "requested_status IN ('present', 'late', 'excused')",
            name="ck_lecture_attendance_correction_requested_status",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_lecture_attendance_correction_status",
        ),
        CheckConstraint(
            "length(reason) BETWEEN 3 AND 500",
            name="ck_lecture_attendance_correction_reason",
        ),
        CheckConstraint(
            "review_reason IS NULL OR length(review_reason) <= 500",
            name="ck_lecture_attendance_correction_review_reason",
        ),
        UniqueConstraint(
            "organization_id", "branch_id", "request_id",
            name="uq_lecture_attendance_correction_scope_id",
        ),
        Index(
            "uq_lecture_attendance_correction_pending",
            "organization_id", "branch_id", "lecture_session_id",
            "student_term_enrollment_id",
            unique=True,
            sqlite_where=text("status = 'pending'"),
            postgresql_where=text("status = 'pending'"),
        ),
        Index(
            "ix_lecture_attendance_correction_status_created",
            "organization_id", "branch_id", "status", "created_at",
        ),
    )

    request_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    branch_id: Mapped[int] = mapped_column(Integer, nullable=False)
    academic_term_id: Mapped[int] = mapped_column(Integer, nullable=False)
    lecture_session_id: Mapped[int] = mapped_column(Integer, nullable=False)
    student_term_enrollment_id: Mapped[int] = mapped_column(Integer, nullable=False)
    original_attendance_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    previous_status: Mapped[str] = mapped_column(String(20), nullable=False)
    requested_status: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    requested_by: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'pending'")
    )
    reviewed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LectureAttendanceCorrectionEvent(Base):
    """Append-only audit event: requested, approved, or rejected."""

    __tablename__ = "lecture_attendance_correction_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "request_id"],
            [
                "lecture_attendance_correction_requests.organization_id",
                "lecture_attendance_correction_requests.branch_id",
                "lecture_attendance_correction_requests.request_id",
            ],
            name="fk_lecture_attendance_correction_event_request_scope",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "actor_type IN ('student', 'admin')",
            name="ck_lecture_attendance_correction_event_actor",
        ),
        CheckConstraint(
            "action IN ('requested', 'approved', 'rejected')",
            name="ck_lecture_attendance_correction_event_action",
        ),
        CheckConstraint(
            "attendance_status_before IN ('present', 'late', 'excused', 'absent')",
            name="ck_lecture_attendance_correction_event_before",
        ),
        CheckConstraint(
            "attendance_status_after IN ('present', 'late', 'excused', 'absent')",
            name="ck_lecture_attendance_correction_event_after",
        ),
        CheckConstraint(
            "length(reason) BETWEEN 3 AND 500",
            name="ck_lecture_attendance_correction_event_reason",
        ),
        Index(
            "ix_lecture_attendance_correction_event_request_time",
            "organization_id", "branch_id", "request_id", "occurred_at",
        ),
    )

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_id: Mapped[int] = mapped_column(Integer, nullable=False)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    branch_id: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_type: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    attendance_status_before: Mapped[str] = mapped_column(String(20), nullable=False)
    attendance_status_after: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
