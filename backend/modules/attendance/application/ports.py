"""Application ports. Production adapters are intentionally not implemented here."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import ContextManager, Protocol

from backend.modules.attendance.domain.gate_event import (
    GateEvent,
    GateEventType,
    GateState,
    IdempotencyRecord,
)


@dataclass(frozen=True, slots=True)
class DeviceAuthenticationRequest:
    device_id: str
    proof: bytes = field(repr=False)


@dataclass(frozen=True, slots=True)
class DevicePrincipal:
    device_id: str
    organization_id: str
    branch_id: str
    attendance_point_id: str
    allowed_event_types: frozenset[GateEventType]


@dataclass(frozen=True, slots=True)
class StudentIdentity:
    student_id: str
    organization_id: str
    branch_id: str
    active: bool


class DeviceAuthenticatorPort(Protocol):
    def authenticate(self, request: DeviceAuthenticationRequest) -> DevicePrincipal:
        """Verify opaque device proof and return server-derived approved scope."""
        ...


class StudentRepositoryPort(Protocol):
    def get_for_scope(
        self, student_id: str, organization_id: str, branch_id: str
    ) -> StudentIdentity | None:
        ...


class GateEventRepositoryPort(Protocol):
    def current_state(self, organization_id: str, branch_id: str, student_id: str) -> GateState:
        ...

    def append(self, event: GateEvent) -> None:
        """Append and update current state in the active transaction."""
        ...


class IdempotencyRepositoryPort(Protocol):
    def get(self, event_id: str) -> IdempotencyRecord | None:
        ...

    def put(self, event_id: str, record: IdempotencyRecord) -> None:
        ...


class AuditWriterPort(Protocol):
    def append(
        self, actor_type: str, actor_id: str, action: str, metadata: dict[str, str]
    ) -> None:
        ...


class ClockPort(Protocol):
    def now(self) -> datetime:
        ...


class GateAttendanceUnitOfWorkPort(Protocol):
    students: StudentRepositoryPort
    attendance: GateEventRepositoryPort
    idempotency: IdempotencyRepositoryPort
    audit: AuditWriterPort

    def __enter__(self) -> GateAttendanceUnitOfWorkPort:
        ...

    def __exit__(self, exc_type, exc_value, traceback) -> bool | None:
        ...


class UnitOfWorkFactoryPort(Protocol):
    def __call__(self) -> ContextManager[GateAttendanceUnitOfWorkPort]:
        ...
