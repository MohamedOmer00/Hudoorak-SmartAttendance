"""Database adapters for PostgreSQL and the local SQLite gate prototype."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, sessionmaker

from backend.models import Student
from backend.models.audit_event import AuditEvent
from backend.models.local_gate_audit_event import LocalGateAuditEvent
from backend.models.gate_attendance import GateAttendanceEvent, GateAttendanceState
from backend.modules.attendance.application.ports import StudentIdentity
from backend.modules.attendance.domain.errors import ConflictError
from backend.modules.attendance.domain.gate_event import (
    GateEvent, GateEventResult, GateEventType, GateState, IdempotencyRecord,
)


def _insert_for_session(session: Session, model):
    dialect_name = session.get_bind().dialect.name
    if dialect_name == "postgresql":
        return pg_insert(model)
    if dialect_name == "sqlite":
        return sqlite_insert(model)
    raise RuntimeError(f"Unsupported attendance database dialect: {dialect_name}")


def _database_id(value: str) -> int:
    """Map current decimal-string domain IDs to the prototype's integer PKs."""
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("The current persistence adapter requires decimal IDs.") from exc
    if result < 1:
        raise ValueError("Database identifiers must be positive integers.")
    return result


class SqlAlchemyStudentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_for_scope(
        self, student_id: str, organization_id: str, branch_id: str
    ) -> StudentIdentity | None:
        try:
            student_pk = _database_id(student_id)
            organization_pk = _database_id(organization_id)
            branch_pk = _database_id(branch_id)
        except ValueError:
            return None

        row = self.session.scalar(
            select(Student).where(
                Student.id == student_pk,
                Student.organization_id == organization_pk,
                Student.branch_id == branch_pk,
            )
        )
        if row is None:
            return None

        return StudentIdentity(
            student_id=str(row.id),
            organization_id=str(row.organization_id),
            branch_id=str(row.branch_id),
            active=row.status == "active",
        )


class SqlAlchemyGateAttendanceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session
        self._locked_rows: dict[tuple[int, int, int], GateAttendanceState] = {}

    def current_state(
        self, organization_id: str, branch_id: str, student_id: str
    ) -> GateState:
        key = (
            _database_id(organization_id),
            _database_id(branch_id),
            _database_id(student_id),
        )
        # Unique PK serializes concurrent first-row creation. FOR UPDATE serializes
        # all later transitions for this student/branch.
        self.session.execute(
            _insert_for_session(self.session, GateAttendanceState)
            .values(
                organization_id=key[0], branch_id=key[1],
                student_id=key[2], state=GateState.OUTSIDE.value,
            )
            .on_conflict_do_nothing(
                index_elements=["organization_id", "branch_id", "student_id"]
            )
        )
        state_query = select(GateAttendanceState).where(
            GateAttendanceState.organization_id == key[0],
            GateAttendanceState.branch_id == key[1],
            GateAttendanceState.student_id == key[2],
        )
        if self.session.get_bind().dialect.name == "postgresql":
            state_query = state_query.with_for_update()
        # SQLite writers are serialized by BEGIN IMMEDIATE in the unit of work.
        row = self.session.scalar(state_query)
        if row is None:
            raise RuntimeError("The locked gate-state row could not be loaded.")
        self._locked_rows[key] = row
        return GateState(row.state)

    def append(self, event: GateEvent) -> None:
        key = (
            _database_id(event.organization_id),
            _database_id(event.branch_id),
            _database_id(event.student_id),
        )
        state_row = self._locked_rows.get(key)
        if state_row is None:
            raise RuntimeError("Gate state must be locked before appending an event.")

        self.session.add(
            GateAttendanceEvent(
                event_id=event.event_id,
                organization_id=key[0],
                branch_id=key[1],
                student_id=key[2],
                device_id=event.device_id,
                attendance_point_id=event.attendance_point_id,
                event_type=event.event_type.value,
                device_sequence=event.device_sequence,
                occurred_at=event.occurred_at,
                received_at=event.received_at,
                payload_digest=event.payload_digest,
            )
        )
        state_row.state = (
            GateState.INSIDE.value
            if event.event_type == GateEventType.ENTRY
            else GateState.OUTSIDE.value
        )
        state_row.last_event_id = event.event_id
        state_row.last_event_at = event.occurred_at
        # Flush the attendance ledger and state update before the audit insert. This
        # makes audit failure exercise rollback of already-written uncommitted rows.
        self.session.flush()


class SqlAlchemyIdempotencyRepository:
    """Use a transaction-scoped advisory lock to serialize event-key retries."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, event_id: str) -> IdempotencyRecord | None:
        # A unique index cannot lock a key while its row does not exist yet.
        dialect_name = self.session.get_bind().dialect.name
        if dialect_name == "postgresql":
            self.session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:event_key, 0))"),
                {"event_key": event_id},
            )
        elif dialect_name != "sqlite":
            raise RuntimeError(f"Unsupported attendance database dialect: {dialect_name}")
        row = self.session.get(GateAttendanceEvent, event_id)
        if row is None:
            return None
        return IdempotencyRecord(
            payload_digest=row.payload_digest,
            result=GateEventResult(
                event_id=row.event_id,
                student_id=str(row.student_id),
                event_type=GateEventType(row.event_type),
                accepted=True,
                replayed=False,
            ),
        )

    def put(self, event_id: str, record: IdempotencyRecord) -> None:
        # The event row is the idempotency record. Flushes all business and audit
        # writes inside the same transaction before the service can report success.
        self.session.flush()
        row = self.session.get(GateAttendanceEvent, event_id)
        if row is None:
            raise RuntimeError("Accepted event was not flushed.")
        if row.payload_digest != record.payload_digest:
            raise ConflictError("The event_id already belongs to a different payload.")


class SqlAlchemyAuditWriter:
    """Write only allow-listed identifiers; never persist device proof or secrets."""

    SAFE_METADATA_KEYS = frozenset({
        "event_id", "student_id", "event_type", "organization_id",
        "branch_id", "device_id", "attendance_point_id",
    })

    def __init__(self, session: Session) -> None:
        self.session = session

    def append(
        self, actor_type: str, actor_id: str, action: str, metadata: dict[str, str]
    ) -> None:
        safe_metadata = {
            key: str(value)[:128]
            for key, value in metadata.items()
            if key in self.SAFE_METADATA_KEYS
        }
        if "event_id" not in safe_metadata:
            raise ValueError("Gate audit event requires a target event identifier.")

        audit_model = (
            AuditEvent
            if self.session.get_bind().dialect.name == "postgresql"
            else LocalGateAuditEvent
        )
        self.session.add(
            audit_model(
                organization_id=_database_id(safe_metadata["organization_id"]),
                branch_id=_database_id(safe_metadata["branch_id"]),
                actor_type=actor_type,
                actor_id=actor_id[:128],
                action=action,
                target_type="GATE_ATTENDANCE_EVENT",
                target_id=safe_metadata["event_id"],
                metadata_json=safe_metadata,
            )
        )


class SqlAlchemyGateAttendanceUnitOfWork:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.students = SqlAlchemyStudentRepository(session)
        self.attendance = SqlAlchemyGateAttendanceRepository(session)
        self.idempotency = SqlAlchemyIdempotencyRepository(session)
        self.audit = SqlAlchemyAuditWriter(session)
        self._transaction: Any = None

    def __enter__(self) -> "SqlAlchemyGateAttendanceUnitOfWork":
        self._transaction = self.session.begin()
        try:
            if self.session.get_bind().dialect.name == "sqlite":
                # Acquire SQLite's reserved write lock before the first read.
                # This serializes gate transitions and exact event retries.
                self.session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        except Exception:
            self._transaction.rollback()
            self.session.close()
            raise
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            if exc_type is None:
                self._transaction.commit()
            else:
                self._transaction.rollback()
        finally:
            self.session.close()
        return False


class SqlAlchemyGateAttendanceUnitOfWorkFactory:
    def __init__(self, session_factory: sessionmaker) -> None:
        self.session_factory = session_factory

    def __call__(self) -> SqlAlchemyGateAttendanceUnitOfWork:
        return SqlAlchemyGateAttendanceUnitOfWork(self.session_factory())
