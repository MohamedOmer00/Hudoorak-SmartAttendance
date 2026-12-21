"""
Trusted administrative services for attendance-point and device lifecycle.

These functions have no public HTTP authorization shortcut. Callers must supply
an authenticated administrator's organization/branch scope and use a DB transaction.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import AttendanceDevice, AttendancePoint, Branch
from backend.models.audit_event import AuditEvent
from backend.models.local_gate_audit_event import LocalGateAuditEvent


class DeviceProvisioningError(Exception):
    """A device or attendance-point administrative operation was rejected."""


@dataclass(frozen=True, slots=True)
class IssuedDeviceCredential:
    device_id: str
    token: str
    credential_version: int


def _write_audit(
    session: Session,
    *,
    organization_id: int,
    branch_id: int,
    actor_id: str,
    action: str,
    target_type: str,
    target_id: str,
    metadata: dict[str, str],
) -> None:
    """
    Write audit events using the model compatible with the active database.

    SQLite uses LocalGateAuditEvent.
    PostgreSQL uses AuditEvent.
    """

    audit_data = {
        "organization_id": organization_id,
        "branch_id": branch_id,
        "actor_type": "USER",
        "actor_id": actor_id[:128],
        "action": action,
        "target_type": target_type,
        "target_id": target_id[:128],
        "metadata_json": metadata,
    }

    database_type = session.get_bind().dialect.name

    if database_type == "sqlite":
        now = datetime.now(timezone.utc)

        session.add(
            LocalGateAuditEvent(
                **audit_data,
                occurred_at=now,
                recorded_at=now,
            )
        )
    else:
        session.add(AuditEvent(**audit_data))


def create_attendance_point(
    session: Session,
    *,
    organization_id: int,
    branch_id: int,
    code: str,
    name: str,
    actor_id: str,
) -> AttendancePoint:

    normalized_code = code.strip().upper()
    normalized_name = name.strip()

    if not normalized_code or len(normalized_code) > 64:
        raise DeviceProvisioningError(
            "Point code must contain 1 to 64 characters."
        )

    if not normalized_name or len(normalized_name) > 200:
        raise DeviceProvisioningError(
            "Point name must contain 1 to 200 characters."
        )

    branch = session.scalar(
        select(Branch).where(
            Branch.id == branch_id,
            Branch.organization_id == organization_id,
            Branch.status == "active",
        )
    )

    if branch is None:
        raise DeviceProvisioningError(
            "Active branch was not found in this institution."
        )

    point = AttendancePoint(
        attendance_point_id=f"ap_{uuid4().hex}",
        organization_id=organization_id,
        branch_id=branch_id,
        code=normalized_code,
        name=normalized_name,
        status="active",
    )

    session.add(point)
    session.flush()

    _write_audit(
        session,
        organization_id=organization_id,
        branch_id=branch_id,
        actor_id=actor_id,
        action="attendance.point.created",
        target_type="ATTENDANCE_POINT",
        target_id=point.attendance_point_id,
        metadata={
            "attendance_point_id": point.attendance_point_id,
            "code": normalized_code,
        },
    )

    return point


def issue_device_credential(
    session: Session,
    *,
    organization_id: int,
    branch_id: int,
    attendance_point_id: str,
    actor_id: str,
    allows_entry: bool = True,
    allows_exit: bool = True,
    expires_at: datetime,
) -> IssuedDeviceCredential:

    if not allows_entry and not allows_exit:
        raise DeviceProvisioningError(
            "A device must be allowed to record entry or exit."
        )

    if expires_at is None:
        raise DeviceProvisioningError(
            "Credential expiry is required."
        )

    if expires_at.tzinfo is None or expires_at.utcoffset() is None:
        raise DeviceProvisioningError(
            "Credential expiry must include a timezone."
        )

    if expires_at <= datetime.now(timezone.utc):
        raise DeviceProvisioningError(
            "Credential expiry must be in the future."
        )

    point = session.scalar(
        select(AttendancePoint).where(
            AttendancePoint.attendance_point_id == attendance_point_id,
            AttendancePoint.organization_id == organization_id,
            AttendancePoint.branch_id == branch_id,
            AttendancePoint.status == "active",
        )
    )

    if point is None:
        raise DeviceProvisioningError(
            "Active attendance point was not found in this scope."
        )

    # 256-bit random bearer token. Never persist or log the raw value.
    token = "hud_dev_" + secrets.token_urlsafe(32)

    digest = hashlib.sha256(token.encode("ascii")).hexdigest()

    device_id = f"dev_{uuid4().hex}"

    device = AttendanceDevice(
        device_id=device_id,
        organization_id=organization_id,
        branch_id=branch_id,
        attendance_point_id=attendance_point_id,
        credential_digest=digest,
        credential_version=1,
        status="active",
        allows_entry=allows_entry,
        allows_exit=allows_exit,
        expires_at=expires_at,
    )

    session.add(device)
    session.flush()

    _write_audit(
        session,
        organization_id=organization_id,
        branch_id=branch_id,
        actor_id=actor_id,
        action="attendance.device.credential_issued",
        target_type="ATTENDANCE_DEVICE",
        target_id=device_id,
        metadata={
            "device_id": device_id,
            "attendance_point_id": attendance_point_id,
            "credential_version": "1",
            "allows_entry": str(allows_entry).lower(),
            "allows_exit": str(allows_exit).lower(),
        },
    )

    return IssuedDeviceCredential(device_id, token, 1)


def rotate_device_credential(
    session: Session,
    *,
    device_id: str,
    organization_id: int,
    branch_id: int,
    actor_id: str,
    expires_at: datetime,
) -> IssuedDeviceCredential:

    device = session.scalar(
        select(AttendanceDevice)
        .where(
            AttendanceDevice.device_id == device_id,
            AttendanceDevice.organization_id == organization_id,
            AttendanceDevice.branch_id == branch_id,
        )
        .with_for_update()
    )

    if device is None or device.status == "revoked":
        raise DeviceProvisioningError(
            "Active device was not found in this scope."
        )

    if expires_at is None:
        raise DeviceProvisioningError(
            "A new credential expiry is required during rotation."
        )

    if expires_at.tzinfo is None or expires_at.utcoffset() is None:
        raise DeviceProvisioningError(
            "Credential expiry must include a timezone."
        )

    if expires_at <= datetime.now(timezone.utc):
        raise DeviceProvisioningError(
            "Credential expiry must be in the future."
        )

    token = "hud_dev_" + secrets.token_urlsafe(32)

    device.credential_digest = hashlib.sha256(
        token.encode("ascii")
    ).hexdigest()

    device.credential_version += 1
    device.status = "active"
    device.revoked_at = None
    device.expires_at = expires_at

    session.flush()

    _write_audit(
        session,
        organization_id=organization_id,
        branch_id=branch_id,
        actor_id=actor_id,
        action="attendance.device.credential_rotated",
        target_type="ATTENDANCE_DEVICE",
        target_id=device_id,
        metadata={
            "device_id": device_id,
            "attendance_point_id": device.attendance_point_id,
            "credential_version": str(device.credential_version),
        },
    )

    return IssuedDeviceCredential(
        device_id,
        token,
        device.credential_version,
    )


def revoke_device(
    session: Session,
    *,
    device_id: str,
    organization_id: int,
    branch_id: int,
    actor_id: str,
) -> None:

    device = session.scalar(
        select(AttendanceDevice)
        .where(
            AttendanceDevice.device_id == device_id,
            AttendanceDevice.organization_id == organization_id,
            AttendanceDevice.branch_id == branch_id,
        )
        .with_for_update()
    )

    if device is None:
        raise DeviceProvisioningError(
            "Device was not found in this scope."
        )

    if device.status == "revoked":
        return

    device.status = "revoked"
    device.revoked_at = datetime.now(timezone.utc)

    session.flush()

    _write_audit(
        session,
        organization_id=organization_id,
        branch_id=branch_id,
        actor_id=actor_id,
        action="attendance.device.revoked",
        target_type="ATTENDANCE_DEVICE",
        target_id=device_id,
        metadata={
            "device_id": device_id,
            "attendance_point_id": device.attendance_point_id,
        },
    )