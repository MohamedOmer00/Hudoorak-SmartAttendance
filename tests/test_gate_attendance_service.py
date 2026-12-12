from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from backend.modules.attendance.application.fakes import (
    FakeAttendanceDatabase, FakeDeviceAuthenticator, FakeUnitOfWorkFactory,
)
from backend.modules.attendance.application.ports import DevicePrincipal, StudentIdentity
from backend.modules.attendance.application.record_gate_event import (
    RecordGateEventCommand, RecordGateEventService,
)
from backend.modules.attendance.domain.errors import (
    ConflictError, DeviceAuthenticationError, ForbiddenError, NotFoundError, ValidationError,
)
from backend.modules.attendance.domain.gate_event import GateEventType


class FixedClock:
    def __init__(self, now: datetime) -> None:
        self.value = now

    def now(self) -> datetime:
        return self.value

    def advance(self, seconds: int = 1) -> None:
        self.value += timedelta(seconds=seconds)


class RecordGateEventTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = FakeAttendanceDatabase()
        self.db.add_student(StudentIdentity("student-001", "org-001", "branch-001", True))
        self.db.add_device(
            DevicePrincipal(
                "camera-001", "org-001", "branch-001", "gate-main",
                frozenset({GateEventType.ENTRY, GateEventType.EXIT}),
            ),
            proof="local-test-proof",
        )
        self.clock = FixedClock(datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc))
        self.service = RecordGateEventService(
            FakeDeviceAuthenticator(self.db), FakeUnitOfWorkFactory(self.db), self.clock
        )

    def command(
        self, *, event_id="event-001", event_type=GateEventType.ENTRY,
        student_id="student-001", proof="local-test-proof",
        occurred_at=None, sequence=1,
    ) -> RecordGateEventCommand:
        return RecordGateEventCommand(
            event_id=event_id,
            student_id=student_id,
            event_type=event_type,
            device_id="camera-001",
            device_proof=proof.encode("utf-8"),
            device_sequence=sequence,
            occurred_at=occurred_at or datetime(2026, 12, 11, 7, 59, tzinfo=timezone.utc),
        )

    def test_entry_persists_event_received_time_audit_and_idempotency(self) -> None:
        result = self.service.execute(self.command())
        self.assertTrue(result.accepted)
        self.assertFalse(result.replayed)
        self.assertEqual(len(self.db.events), 1)
        self.assertEqual(len(self.db.audit_rows), 1)
        self.assertEqual(self.db.events[0].received_at, self.clock.now())
        self.assertEqual(self.db.events[0].attendance_point_id, "gate-main")
        self.assertIn("event-001", self.db.idempotency_rows)

    def test_identical_retry_replays_without_duplicate_side_effects(self) -> None:
        first = self.service.execute(self.command())
        self.clock.advance(30)
        retry = self.service.execute(self.command())
        self.assertFalse(first.replayed)
        self.assertTrue(retry.replayed)
        self.assertEqual(len(self.db.events), 1)
        self.assertEqual(len(self.db.audit_rows), 1)

    def test_same_event_id_with_changed_payload_conflicts(self) -> None:
        self.service.execute(self.command())
        with self.assertRaises(ConflictError):
            self.service.execute(self.command(student_id="student-002"))
        self.assertEqual(len(self.db.events), 1)

    def test_exit_without_open_entry_is_rejected_without_partial_write(self) -> None:
        with self.assertRaises(ConflictError):
            self.service.execute(self.command(event_type=GateEventType.EXIT))
        self.assertEqual(self.db.events, [])
        self.assertEqual(self.db.audit_rows, [])
        self.assertEqual(self.db.idempotency_rows, {})

    def test_multiple_entry_exit_cycles_are_allowed(self) -> None:
        self.service.execute(self.command(event_id="entry-1", sequence=1))
        self.service.execute(
            self.command(event_id="exit-1", event_type=GateEventType.EXIT, sequence=2)
        )
        self.service.execute(self.command(event_id="entry-2", sequence=3))
        self.assertEqual(len(self.db.events), 3)
        self.assertEqual(
            self.db.current_gate_state("org-001", "branch-001", "student-001"), "INSIDE"
        )

    def test_second_entry_without_exit_conflicts(self) -> None:
        self.service.execute(self.command(event_id="entry-1"))
        with self.assertRaises(ConflictError):
            self.service.execute(self.command(event_id="entry-2", sequence=2))
        self.assertEqual(len(self.db.events), 1)

    def test_invalid_device_proof_is_rejected(self) -> None:
        with self.assertRaises(DeviceAuthenticationError):
            self.service.execute(self.command(proof="wrong-proof"))
        self.assertEqual(self.db.events, [])

    def test_unregistered_device_is_rejected(self) -> None:
        command = RecordGateEventCommand(
            event_id="unknown-device",
            student_id="student-001",
            event_type=GateEventType.ENTRY,
            device_id="camera-unknown",
            device_proof=b"local-test-proof",
            device_sequence=1,
            occurred_at=datetime(2026, 12, 11, 7, 59, tzinfo=timezone.utc),
        )
        with self.assertRaises(DeviceAuthenticationError):
            self.service.execute(command)
        self.assertEqual(self.db.events, [])

    def test_student_from_another_branch_is_not_disclosed(self) -> None:
        self.db.add_student(StudentIdentity("student-other", "org-001", "branch-002", True))
        with self.assertRaises(NotFoundError):
            self.service.execute(self.command(student_id="student-other"))
        self.assertEqual(self.db.events, [])

    def test_inactive_student_is_rejected(self) -> None:
        self.db.add_student(StudentIdentity("student-inactive", "org-001", "branch-001", False))
        with self.assertRaises(ForbiddenError):
            self.service.execute(self.command(student_id="student-inactive"))

    def test_naive_event_timestamp_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.execute(self.command(occurred_at=datetime(2026, 12, 11, 7, 59)))

    def test_audit_failure_rolls_back_all_writes(self) -> None:
        self.db.fail_audit = True
        with self.assertRaises(RuntimeError):
            self.service.execute(self.command())
        self.assertEqual(self.db.events, [])
        self.assertEqual(self.db.audit_rows, [])
        self.assertEqual(self.db.idempotency_rows, {})

    def test_boolean_device_sequence_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.execute(self.command(sequence=True))

    def test_device_sequence_above_signed_64_bit_range_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.execute(self.command(sequence=2**63))

    def test_event_id_over_64_characters_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.execute(self.command(event_id="x" * 65))

    def test_event_id_with_surrounding_whitespace_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.execute(self.command(event_id=" event-001 "))

    def test_device_id_over_128_characters_is_rejected(self) -> None:
        command = RecordGateEventCommand(
            event_id="event-001",
            student_id="student-001",
            event_type=GateEventType.ENTRY,
            device_id="d" * 129,
            device_proof=b"local-test-proof",
            device_sequence=1,
            occurred_at=datetime(2026, 12, 11, 7, 59, tzinfo=timezone.utc),
        )
        with self.assertRaises(ValidationError):
            self.service.execute(command)

    def test_device_sequence_must_be_positive(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.execute(self.command(sequence=0))


if __name__ == "__main__":
    unittest.main()
