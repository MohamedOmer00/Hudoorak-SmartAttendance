"""Database-backed gate-device authentication in the caller's transaction.

Only a SHA-256 verifier is persisted. The authenticator can either own a short
read transaction for standalone callers or reuse the attendance UoW Session.
"""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.models import AttendanceDevice, AttendancePoint, Branch, Organization
from backend.modules.attendance.application.ports import (
    DeviceAuthenticationRequest, DevicePrincipal,
)
from backend.modules.attendance.domain.errors import DeviceAuthenticationError
from backend.modules.attendance.domain.gate_event import GateEventType


class SqlAlchemyDeviceAuthenticator:
    def __init__(self, session_factory: sessionmaker) -> None:
        self.session_factory = session_factory

    def authenticate(self, request: DeviceAuthenticationRequest) -> DevicePrincipal:
        with self.session_factory() as session:
            return self.authenticate_in_session(session, request)

    def authenticate_in_session(
        self, session: Session, request: DeviceAuthenticationRequest
    ) -> DevicePrincipal:
        if (
            not request.device_id
            or len(request.device_id) > 64
            or not isinstance(request.proof, bytes)
            or not request.proof
            or len(request.proof) > 256
        ):
            raise DeviceAuthenticationError("Device is not registered or approved.")

        supplied_digest = hashlib.sha256(request.proof).hexdigest()
        now = datetime.now(timezone.utc)
        device = session.scalar(
            select(AttendanceDevice).where(
                AttendanceDevice.device_id == request.device_id
            )
        )
        if device is None or not hmac.compare_digest(
            device.credential_digest, supplied_digest
        ):
            raise DeviceAuthenticationError("Device is not registered or approved.")

        if (
            device.status != "active"
            or device.revoked_at is not None
            or (device.expires_at is not None and device.expires_at <= now)
        ):
            raise DeviceAuthenticationError("Device is not registered or approved.")

        branch = session.scalar(
            select(Branch).where(
                Branch.id == device.branch_id,
                Branch.organization_id == device.organization_id,
                Branch.status == "active",
            )
        )
        organization = session.scalar(
            select(Organization).where(
                Organization.id == device.organization_id,
                Organization.status == "active",
            )
        )
        point = session.scalar(
            select(AttendancePoint).where(
                AttendancePoint.attendance_point_id == device.attendance_point_id,
                AttendancePoint.organization_id == device.organization_id,
                AttendancePoint.branch_id == device.branch_id,
                AttendancePoint.status == "active",
            )
        )
        if branch is None or organization is None or point is None:
            raise DeviceAuthenticationError("Device is not registered or approved.")

        allowed: set[GateEventType] = set()
        if device.allows_entry:
            allowed.add(GateEventType.ENTRY)
        if device.allows_exit:
            allowed.add(GateEventType.EXIT)
        if not allowed:
            raise DeviceAuthenticationError("Device is not registered or approved.")

        return DevicePrincipal(
            device_id=device.device_id,
            organization_id=str(device.organization_id),
            branch_id=str(device.branch_id),
            attendance_point_id=device.attendance_point_id,
            allowed_event_types=frozenset(allowed),
        )
