from datetime import datetime, timezone
import unittest

from backend.academic.enrollment_lifecycle import (
    AcademicYearFreeze,
    EnrollmentContext,
    FreezeStatus,
    LifecycleEventType,
    freeze_academic_year,
    is_attendance_allowed,
    resume_academic_year,
)

UTC = timezone.utc
NOW = datetime(2026, 12, 19, 9, 0, tzinfo=UTC)
LATER = datetime(2026, 12, 19, 9, 5, tzinfo=UTC)


def contexts():
    return (
        EnrollmentContext(
            enrollment_id="enr-term-1",
            student_id="student-1",
            academic_year_id="year-2026",
            term_id="term-1",
            group_id="group-a",
            course_offering_ids=frozenset({"offering-1", "offering-2"}),
        ),
        EnrollmentContext(
            enrollment_id="enr-term-2",
            student_id="student-1",
            academic_year_id="year-2026",
            term_id="term-2",
            group_id="group-a",
            course_offering_ids=frozenset({"offering-3"}),
        ),
        EnrollmentContext(
            enrollment_id="enr-other-year",
            student_id="student-1",
            academic_year_id="year-2027",
            term_id="term-3",
            group_id="group-b",
            course_offering_ids=frozenset({"offering-4"}),
        ),
    )


def make_freeze():
    return freeze_academic_year(
        freeze_id="freeze-1",
        student_id="student-1",
        academic_year_id="year-2026",
        submitted_at=NOW,
        current_contexts=contexts(),
    )[0]


class AcademicYearFreezeTests(unittest.TestCase):
    def test_freeze_captures_all_terms_and_courses_in_the_academic_year(self):
        freeze = make_freeze()
        self.assertEqual(freeze.status, FreezeStatus.FROZEN)
        self.assertEqual(
            {item.enrollment_id for item in freeze.prior_contexts},
            {"enr-term-1", "enr-term-2"},
        )
        self.assertNotIn("enr-other-year", {item.enrollment_id for item in freeze.prior_contexts})

    def test_freeze_emits_audit_event(self):
        freeze, event = freeze_academic_year(
            freeze_id="freeze-1",
            student_id="student-1",
            academic_year_id="year-2026",
            submitted_at=NOW,
            current_contexts=contexts(),
        )
        self.assertEqual(event.event_type, LifecycleEventType.YEAR_FROZEN)
        self.assertEqual(event.freeze_id, freeze.freeze_id)

    def test_duplicate_active_freeze_is_rejected(self):
        current = make_freeze()
        with self.assertRaisesRegex(ValueError, "already exists"):
            freeze_academic_year(
                freeze_id="freeze-2",
                student_id="student-1",
                academic_year_id="year-2026",
                submitted_at=LATER,
                current_contexts=contexts(),
                existing_freezes=(current,),
            )

    def test_freeze_rejects_missing_effective_enrollment_context(self):
        with self.assertRaisesRegex(ValueError, "no effective enrollment"):
            freeze_academic_year(
                freeze_id="freeze-1",
                student_id="student-1",
                academic_year_id="year-2026",
                submitted_at=NOW,
                current_contexts=(),
            )

    def test_freeze_requires_timezone_aware_timestamp(self):
        with self.assertRaisesRegex(ValueError, "explicit timezone"):
            freeze_academic_year(
                freeze_id="freeze-1",
                student_id="student-1",
                academic_year_id="year-2026",
                submitted_at=datetime(2026, 12, 19, 9, 0),
                current_contexts=contexts(),
            )

    def test_attendance_is_blocked_for_frozen_year_only(self):
        freeze = make_freeze()
        self.assertFalse(is_attendance_allowed(
            student_id="student-1",
            academic_year_id="year-2026",
            freezes=(freeze,),
        ))
        self.assertTrue(is_attendance_allowed(
            student_id="student-1",
            academic_year_id="year-2027",
            freezes=(freeze,),
        ))

    def test_resume_is_immediate_and_preserves_exact_prior_context(self):
        freeze = make_freeze()
        resumed, events = resume_academic_year(
            freeze,
            submitted_at=LATER,
            available_group_ids=frozenset({"group-a", "group-b"}),
            available_course_offering_ids=frozenset({
                "offering-1", "offering-2", "offering-3", "offering-4"
            }),
        )
        self.assertEqual(resumed.status, FreezeStatus.RESUMED)
        self.assertEqual(resumed.resumed_at, LATER)
        self.assertEqual(resumed.prior_contexts, freeze.prior_contexts)
        self.assertEqual(events[0].event_type, LifecycleEventType.YEAR_RESUMPTION_REQUESTED)
        self.assertEqual(events[1].event_type, LifecycleEventType.YEAR_RESUMED)
        self.assertTrue(is_attendance_allowed(
            student_id="student-1",
            academic_year_id="year-2026",
            freezes=(resumed,),
        ))

    def test_missing_prior_group_requires_resolution_without_reassignment(self):
        freeze = make_freeze()
        blocked, events = resume_academic_year(
            freeze,
            submitted_at=LATER,
            available_group_ids=frozenset({"group-new"}),
            available_course_offering_ids=frozenset({
                "offering-1", "offering-2", "offering-3"
            }),
        )
        self.assertEqual(blocked.status, FreezeStatus.RESOLUTION_REQUIRED)
        self.assertIsNone(blocked.resumed_at)
        self.assertEqual(blocked.prior_contexts, freeze.prior_contexts)
        self.assertIn("no automatic reassignment", blocked.resolution_reason)
        self.assertEqual(events[-1].event_type, LifecycleEventType.RESUMPTION_BLOCKED)
        self.assertFalse(is_attendance_allowed(
            student_id="student-1",
            academic_year_id="year-2026",
            freezes=(blocked,),
        ))

    def test_missing_course_offering_requires_resolution(self):
        freeze = make_freeze()
        blocked, _ = resume_academic_year(
            freeze,
            submitted_at=LATER,
            available_group_ids=frozenset({"group-a"}),
            available_course_offering_ids=frozenset({"offering-1"}),
        )
        self.assertEqual(blocked.status, FreezeStatus.RESOLUTION_REQUIRED)

    def test_non_frozen_year_cannot_be_resumed_twice(self):
        freeze = make_freeze()
        resumed, _ = resume_academic_year(
            freeze,
            submitted_at=LATER,
            available_group_ids=frozenset({"group-a"}),
            available_course_offering_ids=frozenset({
                "offering-1", "offering-2", "offering-3"
            }),
        )
        with self.assertRaisesRegex(ValueError, "currently frozen"):
            resume_academic_year(
                resumed,
                submitted_at=datetime(2026, 12, 19, 9, 10, tzinfo=UTC),
                available_group_ids=frozenset({"group-a"}),
                available_course_offering_ids=frozenset({
                    "offering-1", "offering-2", "offering-3"
                }),
            )


if __name__ == "__main__":
    unittest.main()
