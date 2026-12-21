from __future__ import annotations

import unittest
from datetime import datetime, timezone

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base
from backend.models import (
    AttendanceDevice,
    AttendancePoint,
    Branch,
    GateAttendanceEvent,
    GateAttendanceState,
    Organization,
    Student,
)
from backend.models.local_gate_audit_event import LocalGateAuditEvent
from backend.modules.attendance.application.ports import DevicePrincipal
from backend.modules.attendance.application.record_gate_event import (
    RecordGateEventCommand,
    RecordGateEventService,
)
from backend.modules.attendance.domain.errors import ConflictError
from backend.modules.attendance.domain.gate_event import GateEventType
from backend.modules.attendance.infrastructure.sqlalchemy_uow import (
    SqlAlchemyGateAttendanceUnitOfWorkFactory,
)


class _Authenticator:
    def authenticate(self, request):
        return DevicePrincipal(
            device_id="local-camera-01",
            organization_id="1",
            branch_id="1",
            attendance_point_id="main-gate",
            allowed_event_types=frozenset({GateEventType.ENTRY, GateEventType.EXIT}),
        )


class _Clock:
    def now(self):
        return datetime(2026, 12, 19, 8, 0, tzinfo=timezone.utc)


class SqliteGateAttendanceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        tables = [
            Organization.__table__,
            Branch.__table__,
            Student.__table__,
            AttendancePoint.__table__,
            AttendanceDevice.__table__,
            GateAttendanceEvent.__table__,
            GateAttendanceState.__table__,
            LocalGateAuditEvent.__table__,
        ]
        Base.metadata.create_all(self.engine, tables=tables)
        self.factory = sessionmaker(
            bind=self.engine, autoflush=False, expire_on_commit=False
        )

        with self.factory.begin() as db:
            organization = Organization(name="Local Test University", code="LOCAL-TEST")
            db.add(organization)
            db.flush()
            branch = Branch(
                organization_id=organization.id,
                name="Main Campus",
                code="MAIN",
            )
            db.add(branch)
            db.flush()
            student = Student(
                organization_id=organization.id,
                branch_id=branch.id,
                student_code="S-100",
                full_name="Synthetic Student",
                status="active",
            )
            db.add(student)
            db.flush()
            self.student_id = student.id
            self.organization_id = organization.id
            self.branch_id = branch.id

        self.service = RecordGateEventService(
            _Authenticator(),
            SqlAlchemyGateAttendanceUnitOfWorkFactory(self.factory),
            _Clock(),
        )

    def tearDown(self):
        self.engine.dispose()

    def command(self, event_id: str, event_type: GateEventType, sequence: int):
        return RecordGateEventCommand(
            event_id=event_id,
            student_id=str(self.student_id),
            event_type=event_type,
            device_id="local-camera-01",
            device_proof=b"local-test-proof",
            device_sequence=sequence,
            occurred_at=datetime(2026, 12, 19, 7, sequence, tzinfo=timezone.utc),
        )

    def test_entry_exit_are_persisted_and_state_changes(self):
        entry = self.service.execute(self.command("evt-entry-1", GateEventType.ENTRY, 1))
        self.assertTrue(entry.accepted)
        self.assertFalse(entry.replayed)

        exit_event = self.service.execute(self.command("evt-exit-1", GateEventType.EXIT, 2))
        self.assertTrue(exit_event.accepted)

        with self.factory() as db:
            events = db.scalars(
                select(GateAttendanceEvent).order_by(GateAttendanceEvent.occurred_at)
            ).all()
            self.assertEqual([row.event_type for row in events], ["ENTRY", "EXIT"])
            state = db.get(
                GateAttendanceState,
                (self.organization_id, self.branch_id, self.student_id),
            )
            self.assertEqual(state.state, "OUTSIDE")
            self.assertEqual(
                db.scalar(select(func.count()).select_from(LocalGateAuditEvent)), 2
            )

    def test_exact_retry_is_idempotent(self):
        command = self.command("evt-retry-1", GateEventType.ENTRY, 1)
        first = self.service.execute(command)
        replay = self.service.execute(command)
        self.assertTrue(first.accepted)
        self.assertFalse(first.replayed)
        self.assertTrue(replay.replayed)
        with self.factory() as db:
            self.assertEqual(
                db.scalar(select(func.count()).select_from(GateAttendanceEvent)), 1
            )

    def test_duplicate_entry_and_exit_without_entry_are_rejected(self):
        with self.assertRaises(ConflictError):
            self.service.execute(self.command("evt-exit-alone", GateEventType.EXIT, 1))

        self.service.execute(self.command("evt-entry-2", GateEventType.ENTRY, 2))
        with self.assertRaises(ConflictError):
            self.service.execute(self.command("evt-entry-3", GateEventType.ENTRY, 3))


if __name__ == "__main__":
    unittest.main()
