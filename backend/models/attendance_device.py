"""Registered gate devices and one-way verifiable credentials."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, Integer, String, func, true, false,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class AttendanceDevice(Base):
    __tablename__ = "attendance_devices"

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_attendance_devices_branch_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "attendance_point_id"],
            [
                "attendance_points.organization_id",
                "attendance_points.branch_id",
                "attendance_points.attendance_point_id",
            ],
            name="fk_attendance_devices_point_scope",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive', 'revoked')",
            name="ck_attendance_devices_status",
        ),
        CheckConstraint(
            "credential_version > 0",
            name="ck_attendance_devices_credential_version",
        ),
        CheckConstraint(
            "length(credential_digest) = 64",
            name="ck_attendance_devices_digest_length",
        ),
        CheckConstraint(
            "allows_entry OR allows_exit",
            name="ck_attendance_devices_allowed_direction",
        ),
        Index(
            "ix_attendance_devices_scope_status",
            "organization_id", "branch_id", "status",
        ),
    )

    device_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[int] = mapped_column(Integer, nullable=False)
    attendance_point_id: Mapped[str] = mapped_column(String(64), nullable=False)
    credential_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    credential_version: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="1"
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="active"
    )
    allows_entry: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=true()
    )
    allows_exit: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=true()
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now()
    )
