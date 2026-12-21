"""Approved room-bound cameras used only for biometric lecture capture."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class BiometricCaptureDevice(Base):
    __tablename__ = "biometric_capture_devices"

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_biometric_capture_devices_branch_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "room_id"],
            ["rooms.organization_id", "rooms.branch_id", "rooms.id"],
            name="fk_biometric_capture_devices_room_scope",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive', 'revoked')",
            name="ck_biometric_capture_devices_status",
        ),
        CheckConstraint(
            "camera_index >= 0",
            name="ck_biometric_capture_devices_camera_index",
        ),
        CheckConstraint(
            "credential_version > 0",
            name="ck_biometric_capture_devices_credential_version",
        ),
        CheckConstraint(
            "length(credential_digest) = 64",
            name="ck_biometric_capture_devices_digest_length",
        ),
        Index(
            "ix_biometric_capture_devices_scope_status",
            "organization_id",
            "branch_id",
            "status",
        ),
        Index(
            "uq_biometric_capture_devices_active_camera_index",
            "camera_index",
            unique=True,
            sqlite_where=text("status = 'active'"),
            postgresql_where=text("status = 'active'"),
        ),
    )

    device_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    branch_id: Mapped[int] = mapped_column(Integer, nullable=False)
    room_id: Mapped[int] = mapped_column(Integer, nullable=False)
    camera_index: Mapped[int] = mapped_column(Integer, nullable=False)
    credential_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    credential_version: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="1"
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="active"
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
