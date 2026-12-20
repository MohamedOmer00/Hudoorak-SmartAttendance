"""Application service for institution gate entry/exit events."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone

from backend.modules.attendance.application.ports import (
    ClockPort,
    DeviceAuthenticationRequest,
    DeviceAuthenticatorPort,
    UnitOfWorkFactoryPort,
)
from backend.modules.attendance.domain.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from backend.modules.attendance.domain.gate_event import (
    GateEvent,
    GateEventResult,
    GateEventType,
    GateState,
    IdempotencyRecord,
)


@dataclass(frozen=True, slots=True)
class RecordGateEventCommand:
    event_id: str
    student_id: str
    event_type: GateEventType
    device_id: str
    device_proof: bytes = field(repr=False)
    device_sequence: int
    occurred_at: datetime


class RecordGateEventService:
    """Validate and atomically record one device-originated gate event.

    The authentication mechanism, PostgreSQL locking strategy, permission policy,
    device clock-drift limits and final audit-retention policy remain adapter/policy
    decisions. This service preserves the ports needed to decide them later.
    """

    def __init__(
        self,
        device_authenticator: DeviceAuthenticatorPort,
        unit_of_work_factory: UnitOfWorkFactoryPort,
        clock: ClockPort,
    ) -> None:
        self._device_authenticator = device_authenticator
        self._unit_of_work_factory = unit_of_work_factory
        self._clock = clock

    @staticmethod
    def _is_aware(value: datetime) -> bool:
        return value.tzinfo is not None and value.utcoffset() is not None

    @classmethod
    def _payload_digest(cls, command: RecordGateEventCommand, principal) -> str:
        # Opaque device proof and server receipt time are intentionally excluded.
        # A legitimate retry may use a rotated proof or arrive later at the server.
        canonical_payload = {
            "event_id": command.event_id,
            "student_id": command.student_id,
            "event_type": command.event_type.value,
            "organization_id": principal.organization_id,
            "branch_id": principal.branch_id,
            "device_id": principal.device_id,
            "attendance_point_id": principal.attendance_point_id,
            "device_sequence": command.device_sequence,
            "occurred_at": command.occurred_at.astimezone(timezone.utc).isoformat(),
        }
        encoded = json.dumps(
            canonical_payload, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    @staticmethod
    def _validate(command: RecordGateEventCommand) -> None:
        required = (command.event_id, command.student_id, command.device_id)
        if any(not isinstance(value, str) or not value.strip() for value in required):
            raise ValidationError("event_id, student_id and device_id are required.")
        if len(command.event_id) > 64:
            raise ValidationError("event_id must not exceed 64 characters.")
        if command.event_id != command.event_id.strip():
            raise ValidationError("event_id must not contain leading or trailing whitespace.")
        if len(command.device_id) > 128:
            raise ValidationError("device_id must not exceed 128 characters.")
        if not isinstance(command.event_type, GateEventType):
            raise ValidationError("event_type is not supported.")
        if not isinstance(command.device_proof, bytes) or not command.device_proof:
            raise ValidationError("A non-empty opaque device proof is required.")
        if (
            isinstance(command.device_sequence, bool)
            or not isinstance(command.device_sequence, int)
            or command.device_sequence < 1
            or command.device_sequence > (2**63 - 1)
        ):
            raise ValidationError("device_sequence must be a positive signed 64-bit integer.")
        if not isinstance(command.occurred_at, datetime) or not RecordGateEventService._is_aware(command.occurred_at):
            raise ValidationError("occurred_at must include a timezone offset.")

    def execute(self, command: RecordGateEventCommand) -> GateEventResult:
        self._validate(command)

        principal = self._device_authenticator.authenticate(
            DeviceAuthenticationRequest(
                device_id=command.device_id,
                proof=command.device_proof,
            )
        )

        if principal.device_id != command.device_id:
            raise ForbiddenError("The authenticated device identity does not match the request.")
        if not principal.organization_id or not principal.branch_id or not principal.attendance_point_id:
            raise ForbiddenError("The approved device scope is incomplete.")
        if command.event_type not in principal.allowed_event_types:
            raise ForbiddenError("This device is not approved for the requested event type.")

        received_at = self._clock.now()
        if not self._is_aware(received_at):
            raise RuntimeError("ClockPort must return a timezone-aware timestamp.")

        digest = self._payload_digest(command, principal)

        with self._unit_of_work_factory() as uow:
            previous = uow.idempotency.get(command.event_id)
            if previous is not None:
                if previous.payload_digest != digest:
                    raise ConflictError("The event_id was already used with a different payload.")
                return replace(previous.result, replayed=True)

            student = uow.students.get_for_scope(
                command.student_id, principal.organization_id, principal.branch_id
            )
            if student is None:
                # Scope filtering belongs in the repository query so cross-tenant
                # records cannot be distinguished from nonexistent records.
                raise NotFoundError("Student record was not found in the active device scope.")
            if not student.active:
                raise ForbiddenError("Inactive students cannot create gate attendance events.")

            current_state = uow.attendance.current_state(
                principal.organization_id,
                principal.branch_id,
                student.student_id,
            )

            # Re-check after acquiring the database-specific serialization lock.
            previous_after_lock = uow.idempotency.get(command.event_id)
            if previous_after_lock is not None:
                if previous_after_lock.payload_digest != digest:
                    raise ConflictError("The event_id was already used with a different payload.")
                return replace(previous_after_lock.result, replayed=True)

            if command.event_type == GateEventType.ENTRY and current_state == GateState.INSIDE:
                raise ConflictError("An open entry already exists; an exit is required first.")
            if command.event_type == GateEventType.EXIT and current_state != GateState.INSIDE:
                raise ConflictError("An exit requires a previously recorded open entry.")

            event = GateEvent(
                event_id=command.event_id,
                payload_digest=digest,
                student_id=student.student_id,
                event_type=command.event_type,
                organization_id=principal.organization_id,
                branch_id=principal.branch_id,
                device_id=principal.device_id,
                attendance_point_id=principal.attendance_point_id,
                device_sequence=command.device_sequence,
                occurred_at=command.occurred_at.astimezone(timezone.utc),
                received_at=received_at.astimezone(timezone.utc),
            )
            result = GateEventResult(
                event_id=event.event_id,
                student_id=event.student_id,
                event_type=event.event_type,
                accepted=True,
                replayed=False,
            )

            # All writes share one database transaction. The PostgreSQL adapter
            # takes an advisory event-key lock and a row lock on the student's gate state.
            uow.attendance.append(event)
            uow.audit.append(
                actor_type="DEVICE",
                actor_id=principal.device_id,
                action="attendance.gate_event.recorded",
                metadata={
                    "event_id": event.event_id,
                    "student_id": event.student_id,
                    "event_type": event.event_type.value,
                    "organization_id": event.organization_id,
                    "branch_id": event.branch_id,
                    "device_id": event.device_id,
                    "attendance_point_id": event.attendance_point_id,
                },
            )
            uow.idempotency.put(
                event.event_id,
                IdempotencyRecord(payload_digest=digest, result=result),
            )

            return result
