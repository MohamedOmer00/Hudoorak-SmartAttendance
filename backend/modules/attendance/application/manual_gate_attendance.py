"""Staff-authorized manual gate event recording with atomic audit evidence."""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.models import Student
from backend.models.gate_attendance import GateAttendanceState
from backend.models.gate_attendance_manual_event import GateAttendanceManualEvent
from backend.modules.attendance.application.database_compat import (
    audit_model_for_session,
    gate_write_transaction,
    insert_for_session,
    lock_idempotency_key,
    lock_row_query_if_supported,
)
from backend.modules.attendance.domain.errors import (
    ConflictError, ForbiddenError, NotFoundError, ValidationError,
)
from backend.modules.attendance.domain.gate_event import GateEventType, GateState


VerificationMethod = Literal["UNIVERSITY_CARD", "STUDENT_NUMBER"]


@dataclass(frozen=True, slots=True)
class ManualGateEventCommand:
    manual_event_id: str
    student_id: str
    event_type: GateEventType
    verification_method: VerificationMethod
    reason: str
    verified_student_number: str | None = None


@dataclass(frozen=True, slots=True)
class ManualGateEventResult:
    manual_event_id: str
    student_id: str
    event_type: GateEventType
    occurred_at: datetime
    replayed: bool = False


def record_manual_gate_event(
    session_factory: sessionmaker,
    *,
    command: ManualGateEventCommand,
    actor_id: str,
    organization_id: int,
    branch_id: int,
    actor_type: Literal["USER", "LOCAL_ADMIN"] = "USER",
) -> ManualGateEventResult:
    if actor_type not in ("USER", "LOCAL_ADMIN"):
        raise ForbiddenError("Unsupported manual gate-event actor type.")
    if not actor_id or len(actor_id) > 128:
        raise ForbiddenError("Authenticated staff identity is missing.")
    if (
        not command.manual_event_id
        or command.manual_event_id != command.manual_event_id.strip()
        or len(command.manual_event_id) > 64
    ):
        raise ValidationError("manual_event_id must contain 1 to 64 trimmed characters.")
    if not command.student_id or len(command.student_id) > 64:
        raise ValidationError("student_id must contain 1 to 64 characters.")
    if command.event_type not in (GateEventType.ENTRY, GateEventType.EXIT):
        raise ValidationError("event_type must be ENTRY or EXIT.")
    if command.verification_method not in ("UNIVERSITY_CARD", "STUDENT_NUMBER"):
        raise ValidationError("A supported student verification method is required.")
    if command.verification_method == "STUDENT_NUMBER":
        if (
            not command.verified_student_number
            or command.verified_student_number != command.verified_student_number.strip()
            or len(command.verified_student_number) > 64
        ):
            raise ValidationError(
                "verified_student_number is required when using STUDENT_NUMBER verification."
            )
    elif command.verified_student_number is not None:
        raise ValidationError(
            "Do not include a student number when UNIVERSITY_CARD verification is selected."
        )
    reason = command.reason.strip()
    if not reason or len(reason) > 500:
        raise ValidationError("A reason of 1 to 500 characters is required.")

    canonical = {
        "manual_event_id": command.manual_event_id,
        "student_id": command.student_id,
        "event_type": command.event_type.value,
        "verification_method": command.verification_method,
        "verified_student_number": command.verified_student_number,
        "reason": reason,
        "actor_id": actor_id,
        "actor_type": actor_type,
        "organization_id": organization_id,
        "branch_id": branch_id,
    }
    payload_digest = hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    with gate_write_transaction(session_factory) as session:
        # PostgreSQL uses an advisory key lock; SQLite already holds BEGIN IMMEDIATE.
        lock_idempotency_key(
            session, namespace="manual-gate", identifier=command.manual_event_id
        )
        existing = session.get(GateAttendanceManualEvent, command.manual_event_id)
        if existing is not None:
            if not hmac.compare_digest(existing.payload_digest, payload_digest):
                raise ConflictError(
                    "The manual_event_id was already used with a different payload."
                )
            return ManualGateEventResult(
                manual_event_id=existing.manual_event_id,
                student_id=str(existing.student_id),
                event_type=GateEventType(existing.event_type),
                occurred_at=existing.occurred_at,
                replayed=True,
            )

        try:
            student_pk = int(command.student_id)
        except (TypeError, ValueError):
            raise NotFoundError("Student record was not found in the active staff scope.")
        student = session.scalar(
            select(Student).where(
                Student.id == student_pk,
                Student.organization_id == organization_id,
                Student.branch_id == branch_id,
                Student.status == "active",
            )
        )
        if student is None:
            raise NotFoundError("Student record was not found in the active staff scope.")

        if command.verification_method == "STUDENT_NUMBER":
            supplied = command.verified_student_number.strip().casefold()
            registered = student.student_code.strip().casefold()
            if not hmac.compare_digest(supplied, registered):
                raise NotFoundError(
                    "Student verification did not match the selected student record."
                )

        session.execute(
            insert_for_session(session, GateAttendanceState)
            .values(
                organization_id=organization_id,
                branch_id=branch_id,
                student_id=student.id,
                state=GateState.OUTSIDE.value,
            )
            .on_conflict_do_nothing(
                index_elements=["organization_id", "branch_id", "student_id"]
            )
        )
        state_query = select(GateAttendanceState).where(
            GateAttendanceState.organization_id == organization_id,
            GateAttendanceState.branch_id == branch_id,
            GateAttendanceState.student_id == student.id,
        )
        state = session.scalar(lock_row_query_if_supported(session, state_query))
        if state is None:
            raise RuntimeError("The locked student gate state could not be loaded.")

        current_state = GateState(state.state)
        if command.event_type == GateEventType.ENTRY and current_state == GateState.INSIDE:
            raise ConflictError("An open entry already exists; an exit is required first.")
        if command.event_type == GateEventType.EXIT and current_state != GateState.INSIDE:
            raise ConflictError("An exit requires a previously recorded open entry.")

        occurred_at = datetime.now(timezone.utc)
        manual_event = GateAttendanceManualEvent(
            manual_event_id=command.manual_event_id,
            organization_id=organization_id,
            branch_id=branch_id,
            student_id=student.id,
            event_type=command.event_type.value,
            verification_method=command.verification_method,
            reason=reason,
            actor_id=actor_id,
            payload_digest=payload_digest,
            occurred_at=occurred_at,
        )
        session.add(manual_event)

        state.state = (
            GateState.INSIDE.value
            if command.event_type == GateEventType.ENTRY
            else GateState.OUTSIDE.value
        )
        # The latest transition is manual, so it must not point to the device ledger.
        state.last_event_id = None
        state.last_event_at = occurred_at

        audit_model = audit_model_for_session(session)
        session.add(
            audit_model(
                organization_id=organization_id,
                branch_id=branch_id,
                actor_type=actor_type,
                actor_id=actor_id,
                action="attendance.gate_event.manual_recorded",
                target_type="GATE_ATTENDANCE_MANUAL_EVENT",
                target_id=command.manual_event_id,
                occurred_at=occurred_at,
                recorded_at=occurred_at,
                metadata_json={
                    "manual_event_id": command.manual_event_id,
                    "student_id": str(student.id),
                    "event_type": command.event_type.value,
                    "verification_method": command.verification_method,
                    "reason": reason,
                },
            )
        )
        session.flush()

        return ManualGateEventResult(
            manual_event_id=command.manual_event_id,
            student_id=str(student.id),
            event_type=command.event_type,
            occurred_at=occurred_at,
            replayed=False,
        )
