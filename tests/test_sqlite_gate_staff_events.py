from __future__ import annotations

import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, event, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from backend.database import Base
from backend.models import (
    Branch,
    GateAttendanceCorrection,
    GateAttendanceEvent,
    GateAttendanceManualEvent,
    GateAttendanceState,
    Organization,
    Student,
)
from backend.models.local_gate_audit_event import LocalGateAuditEvent
from backend.modules.attendance.application.gate_state_correction import (
    CorrectGateStateCommand,
    correct_gate_state,
)
from backend.modules.attendance.application.manual_gate_attendance import (
    ManualGateEventCommand,
    record_manual_gate_event,
)
from backend.modules.attendance.domain.errors import ConflictError, NotFoundError
from backend.modules.attendance.domain.gate_event import GateEventType


class SqliteGateStaffEventTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory(prefix="hudoorak-gate-staff-")
        database_path = Path(self.temp_dir.name) / "staff-gate.db"
        self.engine = create_engine(
            f"sqlite:///{database_path.as_posix()}",
            connect_args={"check_same_thread": False, "timeout": 10},
        )

        @event.listens_for(self.engine, "connect")
        def _enable_foreign_keys(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        tables = [
            Organization.__table__,
            Branch.__table__,
            Student.__table__,
            GateAttendanceEvent.__table__,
            GateAttendanceState.__table__,
            GateAttendanceManualEvent.__table__,
            GateAttendanceCorrection.__table__,
            LocalGateAuditEvent.__table__,
        ]
        Base.metadata.create_all(self.engine, tables=tables)
        self.factory = sessionmaker(
            bind=self.engine, autoflush=False, expire_on_commit=False
        )

        with self.factory.begin() as db:
            organization = Organization(name="SQLite Staff Test", code=f"ORG-{uuid4().hex[:8]}")
            db.add(organization)
            db.flush()
            branch = Branch(
                organization_id=organization.id,
                name="Main Branch",
                code="MAIN",
            )
            db.add(branch)
            db.flush()
            student = Student(
                organization_id=organization.id,
                branch_id=branch.id,
                student_code=f"ST-{uuid4().hex[:8]}",
                full_name="Synthetic Student",
                status="active",
            )
            db.add(student)
            db.flush()
            self.organization_id = organization.id
            self.branch_id = branch.id
            self.student_id = student.id
            self.student_code = student.student_code

        self.actor_id = "staff-synthetic-01"

    def tearDown(self) -> None:
        self.engine.dispose()
        self.temp_dir.cleanup()

    def manual_command(
        self,
        event_id: str,
        event_type: GateEventType,
        *,
        verification_method: str = "UNIVERSITY_CARD",
        verified_student_number: str | None = None,
        reason: str = "Synthetic staff verification.",
    ) -> ManualGateEventCommand:
        return ManualGateEventCommand(
            manual_event_id=event_id,
            student_id=str(self.student_id),
            event_type=event_type,
            verification_method=verification_method,
            reason=reason,
            verified_student_number=verified_student_number,
        )

    def record_manual(self, command: ManualGateEventCommand):
        return record_manual_gate_event(
            self.factory,
            command=command,
            actor_id=self.actor_id,
            organization_id=self.organization_id,
            branch_id=self.branch_id,
        )

    def test_manual_entry_exit_and_exact_retry_write_one_local_audit_each(self) -> None:
        entry_command = self.manual_command(
            "manual-entry-001", GateEventType.ENTRY
        )
        first = self.record_manual(entry_command)
        replay = self.record_manual(entry_command)
        exit_result = self.record_manual(
            self.manual_command("manual-exit-001", GateEventType.EXIT)
        )

        self.assertFalse(first.replayed)
        self.assertTrue(replay.replayed)
        self.assertEqual(exit_result.event_type, GateEventType.EXIT)

        with self.factory() as db:
            state = db.get(
                GateAttendanceState,
                (self.organization_id, self.branch_id, self.student_id),
            )
            self.assertEqual(state.state, "OUTSIDE")
            self.assertIsNone(state.last_event_id)
            self.assertEqual(
                db.scalar(select(func.count()).select_from(GateAttendanceManualEvent)),
                2,
            )
            self.assertEqual(
                db.scalar(select(func.count()).select_from(LocalGateAuditEvent)),
                2,
            )

    def test_manual_id_reuse_with_a_different_payload_is_rejected(self) -> None:
        self.record_manual(
            self.manual_command("manual-collision-001", GateEventType.ENTRY)
        )
        with self.assertRaises(ConflictError):
            self.record_manual(
                self.manual_command(
                    "manual-collision-001",
                    GateEventType.ENTRY,
                    reason="A different reason is a different payload.",
                )
            )

    def test_student_number_is_verified_against_the_scoped_student(self) -> None:
        with self.assertRaises(NotFoundError):
            self.record_manual(
                self.manual_command(
                    "manual-number-bad-001",
                    GateEventType.ENTRY,
                    verification_method="STUDENT_NUMBER",
                    verified_student_number="WRONG-NUMBER",
                )
            )

        result = self.record_manual(
            self.manual_command(
                "manual-number-good-001",
                GateEventType.ENTRY,
                verification_method="STUDENT_NUMBER",
                verified_student_number=self.student_code.lower(),
            )
        )
        self.assertFalse(result.replayed)

    def test_correction_is_append_only_audited_and_idempotent(self) -> None:
        self.record_manual(
            self.manual_command("manual-before-correction", GateEventType.ENTRY)
        )
        command = CorrectGateStateCommand(
            correction_id="correction-001",
            student_id=str(self.student_id),
            corrected_state="OUTSIDE",
            reason="The supervisor verified that the entry was recorded in error.",
        )

        first = correct_gate_state(
            self.factory,
            command=command,
            actor_id=self.actor_id,
            organization_id=self.organization_id,
            branch_id=self.branch_id,
        )
        replay = correct_gate_state(
            self.factory,
            command=command,
            actor_id=self.actor_id,
            organization_id=self.organization_id,
            branch_id=self.branch_id,
        )

        self.assertEqual(first.previous_state.value, "INSIDE")
        self.assertEqual(first.corrected_state.value, "OUTSIDE")
        self.assertFalse(first.replayed)
        self.assertTrue(replay.replayed)

        with self.assertRaises(ConflictError):
            correct_gate_state(
                self.factory,
                command=CorrectGateStateCommand(
                    correction_id=command.correction_id,
                    student_id=command.student_id,
                    corrected_state=command.corrected_state,
                    reason="Changed payload must not reuse the same correction identifier.",
                ),
                actor_id=self.actor_id,
                organization_id=self.organization_id,
                branch_id=self.branch_id,
            )

        with self.factory() as db:
            state = db.get(
                GateAttendanceState,
                (self.organization_id, self.branch_id, self.student_id),
            )
            self.assertEqual(state.state, "OUTSIDE")
            self.assertEqual(
                db.scalar(select(func.count()).select_from(GateAttendanceCorrection)),
                1,
            )
            self.assertEqual(
                db.scalar(
                    select(func.count())
                    .select_from(LocalGateAuditEvent)
                    .where(
                        LocalGateAuditEvent.action == "attendance.gate_state.corrected"
                    )
                ),
                1,
            )

    def test_concurrent_exact_manual_retry_is_serialized_by_sqlite(self) -> None:
        command = self.manual_command(
            "manual-concurrent-001", GateEventType.ENTRY
        )

        def invoke(_index: int):
            return self.record_manual(command)

        with ThreadPoolExecutor(max_workers=6) as executor:
            results = list(executor.map(invoke, range(6)))

        self.assertEqual(sum(not item.replayed for item in results), 1)
        self.assertEqual(sum(item.replayed for item in results), 5)
        with self.factory() as db:
            self.assertEqual(
                db.scalar(select(func.count()).select_from(GateAttendanceManualEvent)),
                1,
            )
            self.assertEqual(
                db.scalar(select(func.count()).select_from(LocalGateAuditEvent)),
                1,
            )

    def test_audit_failure_rolls_back_manual_event_and_state_together(self) -> None:
        LocalGateAuditEvent.__table__.drop(self.engine)

        with self.assertRaises(SQLAlchemyError):
            self.record_manual(
                self.manual_command("manual-audit-failure-001", GateEventType.ENTRY)
            )

        with self.factory() as db:
            self.assertEqual(
                db.scalar(select(func.count()).select_from(GateAttendanceManualEvent)),
                0,
            )
            self.assertEqual(
                db.scalar(select(func.count()).select_from(GateAttendanceState)),
                0,
            )


if __name__ == "__main__":
    unittest.main()
