"""Legal-hold lifecycle for attendance and audit evidence.

This service does not purge records. Automatic retention scheduling is deliberately
disabled until approved legal/privacy retention periods are configured.

The current application operation is branch-scoped. Organization/platform holds are
represented by the persistence model but remain unavailable until their authorization
and target-resolution contracts are approved and implemented.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Type

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.models.audit_event import AuditEvent
from backend.models.gate_attendance import GateAttendanceEvent
from backend.models.gate_attendance_correction import GateAttendanceCorrection
from backend.models.gate_attendance_manual_event import GateAttendanceManualEvent
from backend.models.retention_hold import RetentionHold
from backend.modules.attendance.domain.errors import (
    ConflictError, ForbiddenError, NotFoundError, ValidationError,
)


RECORD_MODELS: dict[str, tuple[Type, str]] = {
    "GATE_EVENT": (GateAttendanceEvent, "event_id"),
    "GATE_MANUAL_EVENT": (GateAttendanceManualEvent, "manual_event_id"),
    "GATE_CORRECTION": (GateAttendanceCorrection, "correction_id"),
    "AUDIT_EVENT": (AuditEvent, "audit_event_id"),
}


def _validate_actor_reason(actor_id: str, reason: str) -> str:
    normalized = reason.strip()
    if not actor_id or len(actor_id) > 128:
        raise ForbiddenError("Authenticated administrator identity is missing.")
    if not normalized or len(normalized) > 500:
        raise ValidationError("A legal-hold reason of 1 to 500 characters is required.")
    return normalized


def _record_exists(
    session: Session,
    *,
    record_type: str,
    record_id: str,
    organization_id: int,
    branch_id: int,
) -> bool:
    model_info = RECORD_MODELS.get(record_type)
    if model_info is None:
        raise ValidationError("The selected record type cannot be placed on hold.")
    model, id_field = model_info
    identifier = getattr(model, id_field)
    query = select(model).where(
        identifier == record_id,
        model.organization_id == organization_id,
        model.branch_id == branch_id,
    )
    if model is AuditEvent:
        query = query.where(AuditEvent.scope_type == "BRANCH")
    row = session.scalar(query)
    return row is not None


def place_retention_hold(
    session_factory: sessionmaker,
    *,
    record_type: str,
    record_id: str,
    organization_id: int,
    branch_id: int,
    actor_id: str,
    reason: str,
) -> RetentionHold:
    normalized_reason = _validate_actor_reason(actor_id, reason)
    if not record_id or len(record_id) > 128:
        raise ValidationError("record_id must contain 1 to 128 characters.")

    with session_factory.begin() as session:
        if not _record_exists(
            session,
            record_type=record_type,
            record_id=record_id,
            organization_id=organization_id,
            branch_id=branch_id,
        ):
            raise NotFoundError("The target record was not found in this institution/branch scope.")

        existing = session.scalar(
            select(RetentionHold).where(
                RetentionHold.scope_type == "BRANCH",
                RetentionHold.organization_id == organization_id,
                RetentionHold.branch_id == branch_id,
                RetentionHold.record_type == record_type,
                RetentionHold.record_id == record_id,
                RetentionHold.released_at.is_(None),
            )
        )
        if existing is not None:
            raise ConflictError("An active legal hold already exists for this record.")

        hold = RetentionHold(
            scope_type="BRANCH",
            organization_id=organization_id,
            branch_id=branch_id,
            record_type=record_type,
            record_id=record_id,
            reason=normalized_reason,
            placed_by=actor_id,
        )
        session.add(hold)
        session.flush()
        session.add(
            AuditEvent(
                scope_type="BRANCH",
                organization_id=organization_id,
                branch_id=branch_id,
                actor_type="USER",
                actor_id=actor_id,
                action="retention.legal_hold.placed",
                target_type="RETENTION_HOLD",
                target_id=hold.hold_id,
                metadata_json={
                    "hold_id": hold.hold_id,
                    "record_type": record_type,
                    "record_id": record_id,
                    "reason": normalized_reason,
                },
            )
        )
        return hold


def release_retention_hold(
    session_factory: sessionmaker,
    *,
    hold_id: str,
    organization_id: int,
    branch_id: int,
    actor_id: str,
    reason: str,
) -> RetentionHold:
    normalized_reason = _validate_actor_reason(actor_id, reason)
    with session_factory.begin() as session:
        hold = session.scalar(
            select(RetentionHold)
            .where(
                RetentionHold.hold_id == hold_id,
                RetentionHold.scope_type == "BRANCH",
                RetentionHold.organization_id == organization_id,
                RetentionHold.branch_id == branch_id,
            )
            .with_for_update()
        )
        if hold is None:
            raise NotFoundError("Legal hold was not found in this institution/branch scope.")
        if hold.released_at is not None:
            raise ConflictError("This legal hold has already been released.")

        now = datetime.now(timezone.utc)
        hold.released_by = actor_id
        hold.released_at = now
        hold.release_reason = normalized_reason
        session.flush()
        session.add(
            AuditEvent(
                scope_type="BRANCH",
                organization_id=organization_id,
                branch_id=branch_id,
                actor_type="USER",
                actor_id=actor_id,
                action="retention.legal_hold.released",
                target_type="RETENTION_HOLD",
                target_id=hold.hold_id,
                occurred_at=now,
                recorded_at=now,
                metadata_json={
                    "hold_id": hold.hold_id,
                    "record_type": hold.record_type,
                    "record_id": hold.record_id,
                    "reason": normalized_reason,
                },
            )
        )
        return hold
