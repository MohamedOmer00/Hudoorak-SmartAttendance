from __future__ import annotations

import threading
import time
import unittest
from datetime import date, datetime
from tempfile import TemporaryDirectory
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import Base
from backend.models.organization import Organization
from backend.models.branch import Branch
from backend.models.student import Student
from backend.models.academic import (
    AcademicCalendarLock, AcademicGroup, AcademicStage, AcademicTerm, AcademicYear,
    Department, Faculty, Specialization, StudentTermEnrollment, StudyLevel,
)
from backend.models.courses import (
    Course, CourseOffering, CourseOfferingGroup, StudentCourseEnrollment,
    StudentCourseEnrollmentEvent,
)
from backend.modules.courses.enrollment_sync import record_course_enrollment_event, sync_course_enrollments
from backend.modules.dashboard.academic_calendar import session_fits_term
from backend.modules.dashboard.academic_admin_api import _lock_academic_calendar


class AcademicRuntimeHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables = [
            Organization.__table__, Branch.__table__, Student.__table__,
            Faculty.__table__, Department.__table__, Specialization.__table__,
            AcademicStage.__table__, AcademicCalendarLock.__table__, AcademicYear.__table__,
            AcademicTerm.__table__, StudyLevel.__table__, AcademicGroup.__table__,
            StudentTermEnrollment.__table__, Course.__table__, CourseOffering.__table__,
            CourseOfferingGroup.__table__, StudentCourseEnrollment.__table__,
            StudentCourseEnrollmentEvent.__table__,
        ]

    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine, tables=self.tables)

    def tearDown(self):
        self.engine.dispose()

    def _seed_course_transfer(self):
        db = Session(self.engine)
        org = Organization(name="Test Institution", code="TEST-ACA")
        db.add(org)
        db.flush()
        branch = Branch(organization_id=org.id, name="Main", code="MAIN")
        faculty = Faculty(organization_id=org.id, code="FAC", name="Faculty")
        db.add_all([branch, faculty])
        db.flush()
        department = Department(organization_id=org.id, faculty_id=faculty.id, code="DEP", name="Department")
        db.add(department)
        db.flush()
        specialization = Specialization(organization_id=org.id, department_id=department.id, code="IT", name="IT")
        stage = AcademicStage(organization_id=org.id, department_id=department.id, code="YEAR-1", name="Year 1", sequence_no=1)
        db.add_all([specialization, stage])
        db.flush()
        year = AcademicYear(organization_id=org.id, code="AY-TEST", name="Test Year", starts_on=date(2026, 9, 1), ends_on=date(2027, 6, 30))
        db.add(year)
        db.flush()
        term = AcademicTerm(organization_id=org.id, academic_year_id=year.id, academic_stage_id=stage.id, code="S1", name="Semester 1", starts_on=date(2026, 9, 1), ends_on=date(2027, 1, 15))
        db.add(term)
        db.flush()
        level = StudyLevel(organization_id=org.id, specialization_id=specialization.id, department_id=department.id, academic_stage_id=stage.id, code="L1", name="Level 1", sequence_no=1)
        db.add(level)
        db.flush()
        group_a = AcademicGroup(organization_id=org.id, branch_id=branch.id, academic_year_id=year.id, academic_stage_id=stage.id, specialization_id=specialization.id, study_level_id=level.id, code="A", name="Group A")
        group_b = AcademicGroup(organization_id=org.id, branch_id=branch.id, academic_year_id=year.id, academic_stage_id=stage.id, specialization_id=specialization.id, study_level_id=level.id, code="B", name="Group B")
        student = Student(organization_id=org.id, branch_id=branch.id, student_code="ST-1", full_name="Test Student")
        db.add_all([group_a, group_b, student])
        db.flush()
        enrollment = StudentTermEnrollment(
            organization_id=org.id, branch_id=branch.id, student_id=student.id,
            academic_term_id=term.id, academic_year_id=year.id, academic_stage_id=stage.id,
            academic_group_id=group_a.id, status="enrolled",
        )
        course = Course(organization_id=org.id, department_id=department.id, code="C-1", name="Course")
        db.add_all([enrollment, course])
        db.flush()
        offering = CourseOffering(
            organization_id=org.id, branch_id=branch.id, academic_term_id=term.id,
            academic_year_id=year.id, academic_stage_id=stage.id, course_id=course.id,
            specialization_id=specialization.id, study_level_id=level.id, status="active",
        )
        db.add(offering)
        db.flush()
        db.add_all([
            CourseOfferingGroup(organization_id=org.id, branch_id=branch.id, academic_term_id=term.id, academic_year_id=year.id, academic_stage_id=stage.id, course_offering_id=offering.id, academic_group_id=group_a.id),
            CourseOfferingGroup(organization_id=org.id, branch_id=branch.id, academic_term_id=term.id, academic_year_id=year.id, academic_stage_id=stage.id, course_offering_id=offering.id, academic_group_id=group_b.id),
        ])
        db.commit()
        return db, enrollment, group_a, group_b, offering

    def test_group_a_to_b_to_a_reactivates_only_transfer_withdrawal_and_keeps_event_history(self):
        db, term_enrollment, group_a, group_b, offering = self._seed_course_transfer()
        try:
            self.assertEqual(sync_course_enrollments(db, term_enrollment), 1)
            db.flush()
            original_a = db.scalar(select(StudentCourseEnrollment).where(
                StudentCourseEnrollment.academic_group_id == group_a.id,
            ))
            self.assertIsNotNone(original_a)
            original_a_id = original_a.id

            original_a.status = "withdrawn"
            original_a.withdrawal_reason = "group_transfer"
            record_course_enrollment_event(
                db, original_a, action="withdrawn_for_group_transfer",
                from_status="enrolled", to_status="withdrawn",
                reason="A to B", actor_id="test-operator",
            )
            term_enrollment.academic_group_id = group_b.id
            self.assertEqual(sync_course_enrollments(db, term_enrollment, actor_id="test-operator"), 1)
            db.flush()
            link_b = db.scalar(select(StudentCourseEnrollment).where(
                StudentCourseEnrollment.academic_group_id == group_b.id,
            ))
            self.assertEqual(link_b.status, "enrolled")

            link_b.status = "withdrawn"
            link_b.withdrawal_reason = "group_transfer"
            record_course_enrollment_event(
                db, link_b, action="withdrawn_for_group_transfer",
                from_status="enrolled", to_status="withdrawn",
                reason="B to A", actor_id="test-operator",
            )
            term_enrollment.academic_group_id = group_a.id
            self.assertEqual(sync_course_enrollments(db, term_enrollment, actor_id="test-operator"), 1)
            db.flush()

            restored_a = db.get(StudentCourseEnrollment, original_a_id)
            self.assertEqual(restored_a.status, "enrolled")
            self.assertIsNone(restored_a.withdrawal_reason)
            self.assertEqual(
                db.scalar(select(StudentCourseEnrollment.id).where(
                    StudentCourseEnrollment.academic_group_id == group_a.id,
                )),
                original_a_id,
            )
            events = db.scalars(select(StudentCourseEnrollmentEvent).order_by(StudentCourseEnrollmentEvent.id)).all()
            self.assertEqual(
                [event.action for event in events],
                [
                    "withdrawn_for_group_transfer",
                    "withdrawn_for_group_transfer",
                    "reactivated_after_group_return",
                ],
            )
            self.assertEqual(events[-1].from_status, "withdrawn")
            self.assertEqual(events[-1].to_status, "enrolled")
            db.commit()
        finally:
            db.close()

    def test_manual_or_unknown_withdrawal_is_never_reactivated(self):
        db, term_enrollment, group_a, group_b, offering = self._seed_course_transfer()
        try:
            manual = StudentCourseEnrollment(
                organization_id=term_enrollment.organization_id,
                branch_id=term_enrollment.branch_id,
                academic_term_id=term_enrollment.academic_term_id,
                academic_year_id=term_enrollment.academic_year_id,
                academic_stage_id=term_enrollment.academic_stage_id,
                student_term_enrollment_id=term_enrollment.id,
                course_offering_id=offering.id,
                academic_group_id=group_a.id,
                status="withdrawn",
                withdrawal_reason="manual",
            )
            db.add(manual)
            db.commit()
            self.assertEqual(sync_course_enrollments(db, term_enrollment), 0)
            self.assertEqual(db.get(StudentCourseEnrollment, manual.id).status, "withdrawn")
        finally:
            db.close()

    def test_inclusive_last_day_and_africa_khartoum_timezone_window(self):
        tz = ZoneInfo("Africa/Khartoum")
        start = datetime(2027, 1, 15, 23, 45, tzinfo=tz)
        end_at_next_midnight = datetime(2027, 1, 16, 0, 0, tzinfo=tz)
        one_minute_too_late = datetime(2027, 1, 16, 0, 1, tzinfo=tz)
        self.assertTrue(session_fits_term(start, end_at_next_midnight, date(2026, 9, 1), date(2027, 1, 15)))
        self.assertFalse(session_fits_term(start, one_minute_too_late, date(2026, 9, 1), date(2027, 1, 15)))
        self.assertFalse(session_fits_term(end_at_next_midnight, one_minute_too_late, date(2026, 9, 1), date(2027, 1, 15)))

    def test_calendar_lock_serializes_writes_for_one_stage_year_pair(self):
        with TemporaryDirectory(prefix="hudoorak-calendar-lock-") as tmp:
            engine = create_engine(
                f"sqlite:///{Path(tmp) / 'locks.sqlite'}",
                connect_args={"check_same_thread": False, "timeout": 5},
            )
            Base.metadata.create_all(engine, tables=[Organization.__table__, AcademicStage.__table__, AcademicYear.__table__, AcademicCalendarLock.__table__, Faculty.__table__, Department.__table__])
            first_has_lock = threading.Event()
            allow_first_commit = threading.Event()
            second_has_lock = threading.Event()
            failures = []

            def first_writer():
                try:
                    with Session(engine) as db:
                        with db.begin():
                            _lock_academic_calendar(db, 1, 10, 20)
                            first_has_lock.set()
                            allow_first_commit.wait(3)
                except Exception as exc:
                    failures.append(exc)

            def second_writer():
                try:
                    first_has_lock.wait(3)
                    with Session(engine) as db:
                        with db.begin():
                            _lock_academic_calendar(db, 1, 10, 20)
                    second_has_lock.set()
                except Exception as exc:
                    failures.append(exc)

            t1 = threading.Thread(target=first_writer)
            t2 = threading.Thread(target=second_writer)
            t1.start()
            t2.start()
            self.assertTrue(first_has_lock.wait(2))
            time.sleep(0.2)
            self.assertFalse(second_has_lock.is_set(), "second transaction passed the calendar lock while first transaction was open")
            allow_first_commit.set()
            t1.join(4)
            t2.join(4)
            self.assertFalse(failures, failures)
            self.assertTrue(second_has_lock.is_set())
            with Session(engine) as db:
                row = db.scalar(select(AcademicCalendarLock).where(
                    AcademicCalendarLock.organization_id == 1,
                    AcademicCalendarLock.academic_year_id == 10,
                    AcademicCalendarLock.academic_stage_id == 20,
                ))
                self.assertEqual(row.lock_version, 2)
            engine.dispose()

    def test_stage_scope_check_constraints_exist_for_all_legacy_nullable_pairs(self):
        expected = {
            "study_levels": "ck_study_levels_stage_scope_pair",
            "student_term_enrollments": "ck_student_term_enrollments_year_stage_pair",
            "course_offerings": "ck_course_offerings_year_stage_pair",
            "course_offering_groups": "ck_course_offering_groups_year_stage_pair",
            "student_course_enrollments": "ck_student_course_enrollments_year_stage_pair",
        }
        for table_name, constraint_name in expected.items():
            constraints = {
                item.name for item in Base.metadata.tables[table_name].constraints
                if getattr(item, "name", None)
            }
            self.assertIn(constraint_name, constraints)

        with self.engine.begin() as connection:
            with self.assertRaises(IntegrityError):
                connection.execute(
                    StudentTermEnrollment.__table__.insert().values(
                        organization_id=1, branch_id=1, student_id=1,
                        academic_term_id=1, academic_year_id=1,
                        academic_stage_id=None, academic_group_id=1,
                    )
                )


if __name__ == "__main__":
    unittest.main()
