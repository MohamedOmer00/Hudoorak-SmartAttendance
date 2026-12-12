"""In-memory adapters for tests only. Never use as production persistence/authentication."""
from __future__ import annotations

from copy import deepcopy
import hmac
from threading import RLock
from typing import Optional

from backend.modules.attendance.application.ports import (
    DeviceAuthenticationRequest,
    DevicePrincipal,
    StudentIdentity,
)
from backend.modules.attendance.domain.errors import (
    ConflictError,
    DeviceAuthenticationError,
)
from backend.modules.attendance.domain.gate_event import (
    GateEvent,
    GateState,
    IdempotencyRecord,
)


class FakeAttendanceDatabase:
    def __init__(self) -> None:
        self.students: dict[str, StudentIdentity] = {}
        self.devices: dict[str, tuple[DevicePrincipal, bytes]] = {}
        self.events: list[GateEvent] = []
        self.states: dict[tuple[str, str, str], GateState] = {}
        self.idempotency_rows: dict[str, IdempotencyRecord] = {}
        self.audit_rows: list[dict[str, object]] = []
        self.fail_audit = False
        self.lock = RLock()

    def add_student(self, student: StudentIdentity) -> None:
        self.students[student.student_id] = student

    def add_device(self, principal: DevicePrincipal, proof: str | bytes) -> None:
        proof_bytes = proof.encode("utf-8") if isinstance(proof, str) else proof
        self.devices[principal.device_id] = (principal, proof_bytes)

    def current_gate_state(self, organization_id: str, branch_id: str, student_id: str) -> str:
        return self.states.get((organization_id, branch_id, student_id), GateState.OUTSIDE).value


class FakeDeviceAuthenticator:
    def __init__(self, database: FakeAttendanceDatabase) -> None:
        self.database = database

    def authenticate(self, request: DeviceAuthenticationRequest) -> DevicePrincipal:
        registered = self.database.devices.get(request.device_id)
        if registered is None:
            raise DeviceAuthenticationError("Device is not registered or approved.")
        principal, expected_proof = registered
        if not hmac.compare_digest(request.proof, expected_proof):
            raise DeviceAuthenticationError("Device proof is invalid.")
        return principal


class _FakeStudentRepository:
    def __init__(self, database: FakeAttendanceDatabase) -> None:
        self.database = database

    def get_for_scope(
        self, student_id: str, organization_id: str, branch_id: str
    ) -> Optional[StudentIdentity]:
        student = self.database.students.get(student_id)
        if student is None:
            return None
        if student.organization_id != organization_id or student.branch_id != branch_id:
            return None
        return student


class _FakeAttendanceRepository:
    def __init__(self, database: FakeAttendanceDatabase) -> None:
        self.database = database

    def current_state(self, organization_id: str, branch_id: str, student_id: str) -> GateState:
        return self.database.states.get(
            (organization_id, branch_id, student_id), GateState.OUTSIDE
        )

    def append(self, event: GateEvent) -> None:
        state_key = (event.organization_id, event.branch_id, event.student_id)
        current = self.current_state(*state_key)
        if event.event_type.value == "ENTRY":
            if current == GateState.INSIDE:
                raise ConflictError("An entry is already open for this student.")
            self.database.states[state_key] = GateState.INSIDE
        else:
            if current != GateState.INSIDE:
                raise ConflictError("An exit requires an open entry.")
            self.database.states[state_key] = GateState.OUTSIDE
        self.database.events.append(event)


class _FakeIdempotencyRepository:
    def __init__(self, database: FakeAttendanceDatabase) -> None:
        self.database = database

    def get(self, event_id: str) -> Optional[IdempotencyRecord]:
        return self.database.idempotency_rows.get(event_id)

    def put(self, event_id: str, record: IdempotencyRecord) -> None:
        if event_id in self.database.idempotency_rows:
            raise ConflictError("Concurrent duplicate event_id; read the canonical result.")
        self.database.idempotency_rows[event_id] = record


class _FakeAuditWriter:
    def __init__(self, database: FakeAttendanceDatabase) -> None:
        self.database = database

    def append(self, actor_type: str, actor_id: str, action: str, metadata: dict[str, str]) -> None:
        if self.database.fail_audit:
            raise RuntimeError("Simulated audit-store failure.")
        self.database.audit_rows.append({
            "actor_type": actor_type,
            "actor_id": actor_id,
            "action": action,
            "metadata": deepcopy(metadata),
        })


class FakeUnitOfWork:
    def __init__(self, database: FakeAttendanceDatabase) -> None:
        self.database = database
        self.students = _FakeStudentRepository(database)
        self.attendance = _FakeAttendanceRepository(database)
        self.idempotency = _FakeIdempotencyRepository(database)
        self.audit = _FakeAuditWriter(database)
        self._snapshot = None

    def __enter__(self) -> FakeUnitOfWork:
        self.database.lock.acquire()
        self._snapshot = deepcopy((
            self.database.events,
            self.database.states,
            self.database.idempotency_rows,
            self.database.audit_rows,
        ))
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            if exc_type is not None and self._snapshot is not None:
                (
                    self.database.events,
                    self.database.states,
                    self.database.idempotency_rows,
                    self.database.audit_rows,
                ) = self._snapshot
        finally:
            self.database.lock.release()
        return False


class FakeUnitOfWorkFactory:
    def __init__(self, database: FakeAttendanceDatabase) -> None:
        self.database = database

    def __call__(self) -> FakeUnitOfWork:
        return FakeUnitOfWork(self.database)
