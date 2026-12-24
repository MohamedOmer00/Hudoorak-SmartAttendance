"""Staff-authorized, append-only gate-state correction service."""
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
from backend.models.gate_attendance_correction import GateAttendanceCorrection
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
from backend.modules.attendance.domain.gate_event import GateState


@dataclass(frozen=True, slots=True)
class CorrectGateStateCommand:
    correction_id: str
    student_id: str
    corrected_state: Literal["INSIDE", "OUTSIDE"]
    reason: str


@dataclass(frozen=True, slots=True)
class CorrectGateStateResult:
    correction_id: str
    student_id: str
    previous_state: GateState
    corrected_state: GateState
    created_at: datetime
    replayed: bool = False


def correct_gate_state(
    session_factory: sessionmaker,
    *,
    command: CorrectGateStateCommand,
    actor_id: str,
    organization_id: int,
    branch_id: int,
    actor_type: Literal["USER", "LOCAL_ADMIN"] = "USER",
) -> CorrectGateStateResult:
    if actor_type not in ("USER", "LOCAL_ADMIN"):
        raise ForbiddenError("Unsupported gate-correction actor type.")
    if not actor_id or len(actor_id) > 128:
        raise ForbiddenError("Authenticated staff identity is missing.")
    if (
        not command.correction_id
        or command.correction_id != command.correction_id.strip()
        or len(command.correction_id) > 64
    ):
        raise ValidationError("correction_id must contain 1 to 64 trimmed characters.")
    if not command.student_id or len(command.student_id) > 64:
        raise ValidationError("student_id must contain 1 to 64 characters.")
    if command.corrected_state not in ("INSIDE", "OUTSIDE"):
        raise ValidationError("corrected_state must be INSIDE or OUTSIDE.")
    reason = command.reason.strip()
    if not reason or len(reason) > 500:
        raise ValidationError("A correction reason of 1 to 500 characters is required.")

    canonical = {
        "correction_id": command.correction_id,
        "student_id": command.student_id,
        "corrected_state": command.corrected_state,
        "reason": reason,
        "actor_id": actor_id,
        "actor_type": actor_type,
        "organization_id": organization_id,
        "branch_id": branch_id,
    }
    digest = hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    with gate_write_transaction(session_factory) as session:
        # PostgreSQL uses an advisory key lock; SQLite already holds BEGIN IMMEDIATE.
        lock_idempotency_key(
            session, namespace="gate-correction", identifier=command.correction_id
        )
        prior = session.get(GateAttendanceCorrection, command.correction_id)
        if prior is not None:
            if not hmac.compare_digest(prior.payload_digest, digest):
                raise ConflictError(
                    "The correction_id was already used with a different payload."
                )
            return CorrectGateStateResult(
                correction_id=prior.correction_id,
                student_id=str(prior.student_id),
                previous_state=GateState(prior.previous_state),
                corrected_state=GateState(prior.corrected_state),
                created_at=prior.created_at,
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

        previous_state = GateState(state.state)
        corrected_state = GateState(command.corrected_state)
        if previous_state == corrected_state:
            raise ConflictError("The requested correction does not change the current state.")

        created_at = datetime.now(timezone.utc)
        correction = GateAttendanceCorrection(
            correction_id=command.correction_id,
            organization_id=organization_id,
            branch_id=branch_id,
            student_id=student.id,
            previous_state=previous_state.value,
            corrected_state=corrected_state.value,
            reason=reason,
            actor_id=actor_id,
            payload_digest=digest,
            created_at=created_at,
        )
        session.add(correction)

        state.state = corrected_state.value
        # The most recent state change came from a correction record, not a device event.
        state.last_event_id = None
        state.last_event_at = created_at

        audit_model = audit_model_for_session(session)
        session.add(
            audit_model(
                organization_id=organization_id,
                branch_id=branch_id,
                actor_type=actor_type,
                actor_id=actor_id,
                action="attendance.gate_state.corrected",
                target_type="GATE_ATTENDANCE_STATE",
                target_id=f"{organization_id}:{branch_id}:{student.id}",
                occurred_at=created_at,
                recorded_at=created_at,
                metadata_json={
                    "correction_id": command.correction_id,
                    "student_id": str(student.id),
                    "previous_state": previous_state.value,
                    "corrected_state": corrected_state.value,
                    "reason": reason,
                },
            )
        )
        session.flush()

        return CorrectGateStateResult(
            correction_id=command.correction_id,
            student_id=str(student.id),
            previous_state=previous_state,
            corrected_state=corrected_state,
            created_at=created_at,
            replayed=False,
        )
