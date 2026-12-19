from datetime import datetime, timedelta, timezone
import unittest

from backend.scheduling import ScheduledOccurrence, ViolationCode, validate_occurrence

UTC = timezone.utc


def occurrence(**overrides):
    values = {
        "occurrence_id": "candidate",
        "organization_id": "org-1",
        "branch_id": "branch-1",
        "doctor_id": "doctor-1",
        "room_id": "room-1",
        "room_branch_id": "branch-1",
        "room_status": "active",
        "room_capacity": 30,
        "group_ids": frozenset({"group-1"}),
        "expected_student_ids": frozenset({"student-1", "student-2"}),
        "starts_at": datetime(2026, 12, 20, 8, 0, tzinfo=UTC),
        "ends_at": datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
    }
    values.update(overrides)
    return ScheduledOccurrence(**values)


class ValidateOccurrenceTests(unittest.TestCase):
    def codes(self, candidate, existing=()):
        return {item.code for item in validate_occurrence(candidate, existing)}

    def test_valid_occurrence_has_no_violations(self):
        self.assertEqual(self.codes(occurrence()), set())

    def test_naive_datetime_is_rejected(self):
        candidate = occurrence(starts_at=datetime(2026, 12, 20, 8, 0))
        self.assertIn(ViolationCode.NAIVE_DATETIME, self.codes(candidate))

    def test_start_must_precede_end(self):
        candidate = occurrence(ends_at=datetime(2026, 12, 20, 8, 0, tzinfo=UTC))
        self.assertIn(ViolationCode.INVALID_INTERVAL, self.codes(candidate))

    def test_exact_adjacency_is_not_a_conflict(self):
        existing = occurrence(
            occurrence_id="existing",
            starts_at=datetime(2026, 12, 20, 6, 0, tzinfo=UTC),
            ends_at=datetime(2026, 12, 20, 8, 0, tzinfo=UTC),
        )
        self.assertEqual(self.codes(occurrence(), [existing]), set())

    def test_doctor_overlap_is_rejected(self):
        existing = occurrence(occurrence_id="existing", room_id="room-2", group_ids=frozenset({"group-2"}))
        self.assertIn(ViolationCode.DOCTOR_OVERLAP, self.codes(occurrence(), [existing]))

    def test_room_overlap_is_rejected(self):
        existing = occurrence(occurrence_id="existing", doctor_id="doctor-2", group_ids=frozenset({"group-2"}))
        self.assertIn(ViolationCode.ROOM_OVERLAP, self.codes(occurrence(), [existing]))

    def test_group_overlap_is_rejected(self):
        existing = occurrence(occurrence_id="existing", doctor_id="doctor-2", room_id="room-2")
        self.assertIn(ViolationCode.GROUP_OVERLAP, self.codes(occurrence(), [existing]))

    def test_student_overlap_across_different_groups_is_rejected(self):
        existing = occurrence(
            occurrence_id="existing",
            doctor_id="doctor-2",
            room_id="room-2",
            group_ids=frozenset({"group-2"}),
            expected_student_ids=frozenset({"student-1", "student-9"}),
        )
        self.assertIn(ViolationCode.STUDENT_OVERLAP, self.codes(occurrence(), [existing]))

    def test_room_capacity_is_enforced_using_unique_students(self):
        self.assertIn(ViolationCode.ROOM_CAPACITY_EXCEEDED, self.codes(occurrence(room_capacity=1)))

    def test_missing_doctor_is_rejected(self):
        self.assertIn(ViolationCode.MISSING_DOCTOR, self.codes(occurrence(doctor_id="")))

    def test_missing_room_is_rejected(self):
        self.assertIn(ViolationCode.MISSING_ROOM, self.codes(occurrence(room_id="")))

    def test_missing_group_is_rejected(self):
        self.assertIn(ViolationCode.MISSING_GROUP, self.codes(occurrence(group_ids=frozenset())))

    def test_non_integer_room_capacity_is_rejected(self):
        self.assertIn(ViolationCode.INVALID_ROOM_CAPACITY, self.codes(occurrence(room_capacity=1.5)))

    def test_room_branch_mismatch_is_rejected(self):
        self.assertIn(ViolationCode.ROOM_BRANCH_MISMATCH, self.codes(occurrence(room_branch_id="branch-2")))

    def test_unavailable_room_is_rejected(self):
        self.assertIn(ViolationCode.ROOM_UNAVAILABLE, self.codes(occurrence(room_status="maintenance")))

    def test_other_organization_is_not_compared(self):
        existing = occurrence(occurrence_id="foreign", organization_id="org-2")
        self.assertEqual(self.codes(occurrence(), [existing]), set())

    def test_candidate_update_does_not_conflict_with_itself(self):
        existing = occurrence(occurrence_id="candidate")
        self.assertEqual(self.codes(occurrence(), [existing]), set())

    def test_timezone_offsets_are_compared_as_instants(self):
        plus_two = timezone(timedelta(hours=2))
        existing = occurrence(
            occurrence_id="existing",
            doctor_id="doctor-2",
            room_id="room-2",
            group_ids=frozenset({"group-2"}),
            starts_at=datetime(2026, 12, 20, 10, 0, tzinfo=plus_two),
            ends_at=datetime(2026, 12, 20, 11, 0, tzinfo=plus_two),
        )
        self.assertIn(ViolationCode.STUDENT_OVERLAP, self.codes(occurrence(), [existing]))


if __name__ == "__main__":
    unittest.main()
