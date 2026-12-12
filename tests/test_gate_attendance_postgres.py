"""PostgreSQL integration tests for gate attendance transaction/concurrency rules.

Set HUDOORAK_TEST_DATABASE_URL to a disposable PostgreSQL database after applying
the Alembic migrations. The class skips safely without that explicit setting.
"""
from __future__ import annotations

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from uuid import uuid4

from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from backend.models import Branch, Organization, Student
from backend.models.audit_event import AuditEvent
from backend.models.gate_attendance import GateAttendanceEvent, GateAttendanceState
from backend.modules.attendance.application.fakes import (
    FakeAttendanceDatabase, FakeDeviceAuthenticator,
)
from backend.modules.attendance.application.ports import DevicePrincipal
from backend.modules.attendance.application.record_gate_event import (
    RecordGateEventCommand, RecordGateEventService,
)
from backend.modules.attendance.domain.errors import ConflictError, NotFoundError
from backend.modules.attendance.domain.gate_event import GateEventType
from backend.modules.attendance.infrastructure.sqlalchemy_uow import (
    SqlAlchemyGateAttendanceUnitOfWorkFactory,
)


DATABASE_URL = os.getenv("HUDOORAK_TEST_DATABASE_URL")


@unittest.skipUnless(DATABASE_URL, "requires disposable PostgreSQL test database")
class GateAttendancePostgreSQLIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine(
            DATABASE_URL, pool_pre_ping=True, pool_size=6, max_overflow=2
        )
        cls.SessionFactory = sessionmaker(
            bind=cls.engine, autoflush=False, expire_on_commit=False
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()

    def setUp(self) -> None:
        self.suffix = uuid4().hex[:10]
        with self.SessionFactory.begin() as session:
            organization = Organization(
                name=f"Integration Org {self.suffix}",
                code=f"IT-{self.suffix}",
                status="active",
            )
            session.add(organization)
            session.flush()
            branch = Branch(
                organization_id=organization.id,
                name=f"Integration Branch {self.suffix}",
                code=f"B-{self.suffix}",
                status="active",
            )
            session.add(branch)
            session.flush()
            student = Student(
                organization_id=organization.id,
                branch_id=branch.id,
                student_code=f"S-{self.suffix}",
                full_name="Integration Test Student",
                status="active",
            )
            session.add(student)
            session.flush()
            self.organization_id = organization.id
            self.branch_id = branch.id
            self.student_id = student.id

        self.fake_db = FakeAttendanceDatabase()
        principal = DevicePrincipal(
            device_id="integration-camera-01",
            organization_id=str(self.organization_id),
            branch_id=str(self.branch_id),
            attendance_point_id="integration-gate-01",
            allowed_event_types=frozenset({GateEventType.ENTRY, GateEventType.EXIT}),
        )
        self.fake_db.add_device(principal, proof="test-only-device-proof")
        self.clock_time = datetime.now(timezone.utc)
        self.service = RecordGateEventService(
            FakeDeviceAuthenticator(self.fake_db),
            SqlAlchemyGateAttendanceUnitOfWorkFactory(self.SessionFactory),
            _FixedClock(self.clock_time),
        )

    def tearDown(self) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                delete(AuditEvent).where(AuditEvent.organization_id == self.organization_id)
            )
            connection.execute(
                delete(GateAttendanceState).where(
                    GateAttendanceState.organization_id == self.organization_id
                )
            )
            connection.execute(
                delete(GateAttendanceEvent).where(
                    GateAttendanceEvent.organization_id == self.organization_id
                )
            )
            connection.execute(delete(Student).where(Student.id == self.student_id))
            connection.execute(delete(Branch).where(Branch.id == self.branch_id))
            connection.execute(
                delete(Organization).where(Organization.id == self.organization_id)
            )

    def command(
        self,
        event_id: str | None = None,
        event_type: GateEventType = GateEventType.ENTRY,
        student_id: int | None = None,
        sequence: int = 1,
    ) -> RecordGateEventCommand:
        return RecordGateEventCommand(
            event_id=event_id or str(uuid4()),
            student_id=str(student_id or self.student_id),
            event_type=event_type,
            device_id="integration-camera-01",
            device_proof=b"test-only-device-proof",
            device_sequence=sequence,
            occurred_at=self.clock_time,
        )

    def counts(self) -> tuple[int, int, int]:
        with self.SessionFactory() as session:
            events = session.scalar(select(func.count()).select_from(GateAttendanceEvent))
            states = session.scalar(select(func.count()).select_from(GateAttendanceState))
            audits = session.scalar(select(func.count()).select_from(AuditEvent))
            return int(events or 0), int(states or 0), int(audits or 0)

    def test_entry_and_exit_commit_with_audit(self) -> None:
        entry = self.service.execute(self.command(event_type=GateEventType.ENTRY))
        exit_result = self.service.execute(
            self.command(event_type=GateEventType.EXIT, sequence=2)
        )
        self.assertTrue(entry.accepted)
        self.assertTrue(exit_result.accepted)
        self.assertEqual(self.counts(), (2, 1, 2))
        with self.SessionFactory() as session:
            state = session.get(
                GateAttendanceState,
                (self.organization_id, self.branch_id, self.student_id),
            )
            self.assertEqual(state.state, "OUTSIDE")
            audit = session.scalar(select(AuditEvent))
            self.assertEqual(audit.target_type, "GATE_ATTENDANCE_EVENT")
            self.assertNotIn("device_proof", audit.metadata_json)

    def test_same_event_id_same_payload_replays_without_duplicate_writes(self) -> None:
        event_id = str(uuid4())
        first = self.service.execute(self.command(event_id=event_id))
        replay = self.service.execute(self.command(event_id=event_id))
        self.assertFalse(first.replayed)
        self.assertTrue(replay.replayed)
        self.assertEqual(self.counts(), (1, 1, 1))

    def test_same_event_id_changed_payload_conflicts_without_extra_writes(self) -> None:
        event_id = str(uuid4())
        self.service.execute(self.command(event_id=event_id))
        with self.assertRaises(ConflictError):
            self.service.execute(self.command(event_id=event_id, student_id=999999))
        self.assertEqual(self.counts(), (1, 1, 1))

    def test_same_event_id_concurrent_retry_writes_once_and_replays(self) -> None:
        barrier = Barrier(2)
        event_id = str(uuid4())

        def submit():
            barrier.wait(timeout=10)
            return self.service.execute(self.command(event_id=event_id))

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(lambda _index: submit(), range(2)))

        self.assertEqual(sum(1 for item in outcomes if item.replayed), 1)
        self.assertEqual(sum(1 for item in outcomes if not item.replayed), 1)
        self.assertEqual(self.counts(), (1, 1, 1))

    def test_two_concurrent_entries_allow_exactly_one(self) -> None:
        barrier = Barrier(2)

        def submit(event_id: str, sequence: int):
            barrier.wait(timeout=10)
            try:
                return self.service.execute(
                    self.command(event_id=event_id, sequence=sequence)
                )
            except ConflictError as exc:
                return exc

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(submit, str(uuid4()), 101),
                executor.submit(submit, str(uuid4()), 102),
            ]
            outcomes = [future.result(timeout=20) for future in futures]

        accepted = [item for item in outcomes if not isinstance(item, Exception)]
        conflicts = [item for item in outcomes if isinstance(item, ConflictError)]
        self.assertEqual(len(accepted), 1)
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(self.counts(), (1, 1, 1))

    def test_cross_tenant_student_is_not_disclosed(self) -> None:
        with self.SessionFactory.begin() as session:
            other_org = Organization(
                name=f"Other Org {self.suffix}",
                code=f"OT-{self.suffix}",
                status="active",
            )
            session.add(other_org)
            session.flush()
            other_branch = Branch(
                organization_id=other_org.id,
                name=f"Other Branch {self.suffix}",
                code=f"OB-{self.suffix}",
                status="active",
            )
            session.add(other_branch)
            session.flush()
            other_student = Student(
                organization_id=other_org.id,
                branch_id=other_branch.id,
                student_code=f"OS-{self.suffix}",
                full_name="Other Tenant Student",
                status="active",
            )
            session.add(other_student)
            session.flush()
            self.other_org_id = other_org.id
            self.other_branch_id = other_branch.id
            self.other_student_id = other_student.id

        try:
            with self.assertRaises(NotFoundError):
                self.service.execute(self.command(student_id=self.other_student_id))
            self.assertEqual(self.counts(), (0, 0, 0))
        finally:
            with self.engine.begin() as connection:
                connection.execute(
                    delete(Student).where(Student.id == self.other_student_id)
                )
                connection.execute(
                    delete(Branch).where(Branch.id == self.other_branch_id)
                )
                connection.execute(
                    delete(Organization).where(Organization.id == self.other_org_id)
                )

    def test_same_tenant_other_branch_student_is_not_disclosed(self) -> None:
        with self.SessionFactory.begin() as session:
            other_branch = Branch(
                organization_id=self.organization_id,
                name=f"Second Branch {self.suffix}",
                code=f"SB-{self.suffix}",
                status="active",
            )
            session.add(other_branch)
            session.flush()
            other_student = Student(
                organization_id=self.organization_id,
                branch_id=other_branch.id,
                student_code=f"SS-{self.suffix}",
                full_name="Same Tenant Other Branch Student",
                status="active",
            )
            session.add(other_student)
            session.flush()
            self.other_branch_id = other_branch.id
            self.other_student_id = other_student.id

        try:
            with self.assertRaises(NotFoundError):
                self.service.execute(self.command(student_id=self.other_student_id))
            self.assertEqual(self.counts(), (0, 0, 0))
        finally:
            with self.engine.begin() as connection:
                connection.execute(
                    delete(Student).where(Student.id == self.other_student_id)
                )
                connection.execute(
                    delete(Branch).where(Branch.id == self.other_branch_id)
                )

    def test_audit_failure_rolls_back_event_and_state(self) -> None:
        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                """
                CREATE OR REPLACE FUNCTION public.hudoorak_test_fail_audit()
                RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    RAISE EXCEPTION 'simulated audit write failure';
                END;
                $$
                """
            )
            connection.exec_driver_sql(
                """
                CREATE TRIGGER hudoorak_test_fail_audit_trigger
                BEFORE INSERT ON audit.audit_events
                FOR EACH ROW EXECUTE FUNCTION public.hudoorak_test_fail_audit()
                """
            )

        try:
            with self.assertRaises(SQLAlchemyError):
                self.service.execute(self.command())
            self.assertEqual(self.counts(), (0, 0, 0))
        finally:
            with self.engine.begin() as connection:
                connection.exec_driver_sql(
                    "DROP TRIGGER IF EXISTS hudoorak_test_fail_audit_trigger "
                    "ON audit.audit_events"
                )
                connection.exec_driver_sql(
                    "DROP FUNCTION IF EXISTS public.hudoorak_test_fail_audit()"
                )


class _FixedClock:
    def __init__(self, value: datetime) -> None:
        self.value = value

    def now(self) -> datetime:
        return self.value


if __name__ == "__main__":
    unittest.main()
