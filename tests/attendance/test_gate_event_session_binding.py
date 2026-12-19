from __future__ import annotations

import unittest
from datetime import datetime, timezone

from backend.modules.attendance.application.ports import (
    DevicePrincipal,
    StudentIdentity,
)
from backend.modules.attendance.application.record_gate_event import (
    RecordGateEventCommand,
    RecordGateEventService,
)
from backend.modules.attendance.domain.gate_event import GateEventType, GateState


class _Clock:
    def now(self):
        return datetime(2026, 12, 19, 8, 0, tzinfo=timezone.utc)


class _DeviceAuthenticator:
    def __init__(self):
        self.session_seen = None
        self.standalone_calls = 0

    def authenticate(self, request):
        self.standalone_calls += 1
        raise AssertionError("The request path must reuse the attendance UoW Session.")

    def authenticate_in_session(self, session, request):
        self.session_seen = session
        return DevicePrincipal(
            device_id=request.device_id,
            organization_id="1001",
            branch_id="880001",
            attendance_point_id="point-1",
            allowed_event_types=frozenset({GateEventType.ENTRY, GateEventType.EXIT}),
        )


class _Idempotency:
    def __init__(self):
        self.record = None

    def get(self, event_id):
        return self.record

    def put(self, event_id, record):
        self.record = record


class _Students:
    def get_for_scope(self, student_id, organization_id, branch_id):
        return StudentIdentity(
            student_id=student_id,
            organization_id=organization_id,
            branch_id=branch_id,
            active=True,
        )


class _Attendance:
    def __init__(self):
        self.events = []

    def current_state(self, organization_id, branch_id, student_id):
        return GateState.OUTSIDE

    def append(self, event):
        self.events.append(event)


class _Audit:
    def __init__(self):
        self.events = []

    def append(self, **kwargs):
        self.events.append(kwargs)


class _UnitOfWork:
    def __init__(self):
        self.session = object()
        self.idempotency = _Idempotency()
        self.students = _Students()
        self.attendance = _Attendance()
        self.audit = _Audit()
        self.exit_type = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.exit_type = exc_type
        return False


class GateEventSessionBindingTests(unittest.TestCase):
    def test_device_proof_and_attendance_write_share_exact_uow_session(self):
        authenticator = _DeviceAuthenticator()
        uow = _UnitOfWork()
        service = RecordGateEventService(
            authenticator,
            lambda: uow,
            _Clock(),
        )
        result = service.execute(
            RecordGateEventCommand(
                event_id="event-1",
                student_id="501",
                event_type=GateEventType.ENTRY,
                device_id="device-1",
                device_proof=b"synthetic-device-proof",
                device_sequence=1,
                occurred_at=datetime(2026, 12, 19, 7, 59, tzinfo=timezone.utc),
            )
        )

        self.assertEqual(result.event_id, "event-1")
        self.assertIs(authenticator.session_seen, uow.session)
        self.assertEqual(authenticator.standalone_calls, 0)
        self.assertEqual(len(uow.attendance.events), 1)
        self.assertEqual(len(uow.audit.events), 1)
        self.assertIsNone(uow.exit_type)


if __name__ == "__main__":
    unittest.main()
