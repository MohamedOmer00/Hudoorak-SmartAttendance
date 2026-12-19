from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timezone
from decimal import Decimal
from threading import Barrier
from time import sleep
from uuid import UUID

import pytest
from sqlalchemy import insert, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError
from sqlalchemy.orm import Session

from tests.persistence_contract.models import (
    AcademicGroup, AcademicRoom, AcademicTeachingAssignment, AcademicTerm,
    AcademicYearFreeze, AttendanceCourseContext, AttendanceScoringPolicy,
    AttendanceScoringRule, BranchCalendarOverride, CourseOffering, CourseResult,
    FreezeCourseContext, FreezeTermContext, IdentityMembership, IdentitySession,
    IdentityUser, IdentityUserContact, LectureAttendance, LectureAttendanceScore,
    LectureSession, LectureSessionGroup, LectureSessionOffering,
    NotificationOutbox, OrganizationCalendarSettings, PublicStudent,
    SchedulePlan, ScheduleSlot, ScheduleSlotGroup, StudentCourseAttempt,
    StudentCourseEnrollment, StudentIdentityLink, StudentProgressionDecision,
    StudentTermEnrollment, StudyLevel,
)
from tests.persistence_contract.scheduling import (
    assert_session_capacity, assert_term_within_year, publish_schedule_plan,
    validate_iana_timezone_name, validate_schedule_plan,
)
from tests.persistence_contract.support import (
    ATTEMPT, COURSE_ENROLLMENT, COURSE_2, EMPLOYEE, EMPLOYEE_2, EMPLOYEE_3, END, GROUP, GROUP_2, LECTURE,
    LEVEL, MEMBERSHIP, OFFERING, ORG, RESULT, ROOM, SCHEDULE_PLAN, SCHEDULE_SLOT, START, SPECIALIZATION, STUDENT,
    TERM, TERM_ENROLLMENT, USER, USER_2, USER_3, YEAR, seed_core, uid,
)


UTC = timezone.utc


def _session_row(session_id: UUID, *, room_id=ROOM, employee_id=EMPLOYEE, start=START, end=END):
    return LectureSession(
        lecture_session_id=session_id, organization_id=ORG,
        schedule_slot_id=SCHEDULE_SLOT, schedule_plan_id=SCHEDULE_PLAN,
        branch_id=10, study_level_id=LEVEL,
        responsible_employee_id=employee_id, room_id=room_id,
        scheduled_start_at=start, scheduled_end_at=end, session_state="scheduled",
    )


def _add_second_employee(session: Session) -> UUID:
    from tests.persistence_contract.models import IdentityEmployee
    session.add(IdentityEmployee(
        employee_id=EMPLOYEE_2, organization_id=ORG, user_id=USER_2,
        employee_reference="EMP-2", employment_state="active",
    ))
    session.flush()
    return EMPLOYEE_2


def _add_third_employee(session: Session) -> UUID:
    from tests.persistence_contract.models import IdentityEmployee
    session.add(IdentityEmployee(
        employee_id=EMPLOYEE_3, organization_id=ORG, user_id=USER_3,
        employee_reference="EMP-3", employment_state="active",
    ))
    session.flush()
    return EMPLOYEE_3


def test_catalog_proves_public_compatibility_and_composite_constraints(g3_engine):
    seed_core(g3_engine)
    with g3_engine.connect() as conn:
        names = set(conn.execute(text("""
            SELECT conname FROM pg_constraint
             WHERE connamespace IN ('public'::regnamespace, 'identity'::regnamespace, 'academic'::regnamespace)
        """)).scalars())
        assert {
            "uq_g3_public_branches_org_id",
            "uq_g3_public_students_org_id",
            "fk_g3_memberships_branch_org",
            "fk_g3_sessions_user_membership",
            "fk_g3_ste_student",
            "fk_g3_sce_exact_term_placement",
            "fk_g3_sce_eligible_group",
            "fk_g3_lecture_study_level",
            "ex_g3_lecture_room_no_overlap",
            "ex_g3_lecture_employee_no_overlap",
            "ex_g3_group_no_overlap",
        } <= names

        indexes = set(conn.execute(text("""
            SELECT indexname FROM pg_indexes
             WHERE schemaname IN ('identity', 'academic')
        """)).scalars())
        assert "uq_g3_ste_current_student_term" in indexes
        assert "uq_g3_student_link_active_student" in indexes

        public_types = dict(conn.execute(text("""
            SELECT column_name, data_type
              FROM information_schema.columns
             WHERE table_schema='public' AND table_name='students'
               AND column_name IN ('id', 'organization_id', 'branch_id')
        """)).all())
        assert public_types == {
            "id": "integer", "organization_id": "integer", "branch_id": "integer"
        }
        user_type = conn.execute(text("""
            SELECT data_type FROM information_schema.columns
             WHERE table_schema='identity' AND table_name='users' AND column_name='user_id'
        """)).scalar_one()
        assert user_type == "uuid"
        assert conn.execute(text("""
            SELECT count(*) FROM information_schema.tables
             WHERE table_schema='tenant'
        """)).scalar_one() == 0


def test_legacy_student_branch_is_optional_but_cannot_cross_organization(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        # G2 permits an institutional Student without an assigned Branch.
        assert session.get(PublicStudent, STUDENT) is not None
        unassigned = session.get(PublicStudent, 102)
        assert unassigned is not None and unassigned.branch_id is None

        session.add(PublicStudent(
            id=103, organization_id=ORG, branch_id=20,
            student_code="BAD-CROSS-BRANCH", full_name="Synthetic mismatch", status="active",
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_membership_scope_is_bound_to_the_public_branch_owner(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(IdentityMembership(
            membership_id=uid(111), user_id=USER_2, organization_id=ORG,
            scope_type="branch", branch_id=20, membership_state="active",
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_session_selected_membership_must_belong_to_the_same_user(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(IdentitySession(
            session_id=uid(1201), user_id=USER_2,
            session_secret_digest=b"s" * 32, csrf_token_digest=b"c" * 32,
            credential_version=1, selected_context_kind="tenant_membership",
            selected_membership_id=MEMBERSHIP, context_version=0,
            session_policy_version="g3-test-v1",
            issued_at=START, last_activity_at=START,
            idle_expires_at=END, absolute_expires_at=END,
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_session_context_and_revocation_pairs_are_checked(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(IdentitySession(
            session_id=uid(1202), user_id=USER,
            session_secret_digest=b"a" * 32, csrf_token_digest=b"b" * 32,
            credential_version=1, selected_context_kind="none",
            selected_membership_id=MEMBERSHIP, context_version=0,
            session_policy_version="g3-test-v1",
            issued_at=START, last_activity_at=START,
            idle_expires_at=END, absolute_expires_at=END,
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_session_revocation_timestamp_and_reason_must_be_paired(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(IdentitySession(
            session_id=uid(1203), user_id=USER,
            session_secret_digest=b"d" * 32, csrf_token_digest=b"e" * 32,
            credential_version=1, selected_context_kind="none",
            selected_membership_id=None, context_version=0,
            session_policy_version="g3-test-v1",
            issued_at=START, last_activity_at=START,
            idle_expires_at=END, absolute_expires_at=END,
            revoked_at=END, revocation_reason=None,
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_student_identity_link_uses_tenant_qualified_student_reference(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(StudentIdentityLink(
            student_identity_link_id=uid(1301), organization_id=2,
            student_id=STUDENT, user_id=USER, link_state="active", linked_at=START,
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_academic_term_and_group_relationships_are_organization_scoped(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(StudentTermEnrollment(
            student_term_enrollment_id=uid(1401), organization_id=2,
            student_id=200, academic_term_id=TERM, academic_group_id=GROUP,
            enrollment_state="active", effective_from=START,
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_student_term_transfer_preserves_old_placement_and_one_current_row(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(StudentTermEnrollment(
            student_term_enrollment_id=uid(1402), organization_id=ORG,
            student_id=STUDENT, academic_term_id=TERM, academic_group_id=GROUP_2,
            enrollment_state="active", effective_from=END,
        ))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    with Session(g3_engine) as session:
        current = session.get(StudentTermEnrollment, TERM_ENROLLMENT)
        current.enrollment_state = "transferred"
        current.effective_to = END
        session.add(StudentTermEnrollment(
            student_term_enrollment_id=uid(1403), organization_id=ORG,
            student_id=STUDENT, academic_term_id=TERM, academic_group_id=GROUP_2,
            enrollment_state="active", effective_from=END,
        ))
        session.commit()
        rows = session.scalars(select(StudentTermEnrollment).where(
            StudentTermEnrollment.organization_id == ORG,
            StudentTermEnrollment.student_id == STUDENT,
            StudentTermEnrollment.academic_term_id == TERM,
        )).all()
        assert len(rows) == 2
        assert {row.academic_group_id for row in rows} == {GROUP, GROUP_2}


def test_course_enrollment_must_match_exact_term_placement_and_eligible_group(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(StudentTermEnrollment(
            student_term_enrollment_id=uid(1501), organization_id=ORG,
            student_id=101, academic_term_id=TERM, academic_group_id=GROUP_2,
            enrollment_state="active", effective_from=START,
        ))
        session.flush()
        session.add(StudentCourseEnrollment(
            student_course_enrollment_id=uid(1502), organization_id=ORG,
            student_term_enrollment_id=uid(1501), student_id=101,
            academic_term_id=TERM, academic_group_id=GROUP_2,
            course_offering_id=OFFERING, enrollment_state="active",
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_course_attempt_and_result_corrections_are_append_only_versions(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(StudentCourseAttempt(
            student_course_attempt_id=uid(1601), organization_id=ORG,
            student_course_enrollment_id=COURSE_ENROLLMENT, attempt_no=1,
            attempt_state="completed", started_at=START, completed_at=END,
        ))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    with Session(g3_engine) as session:
        session.add(CourseResult(
            course_result_id=uid(1602), organization_id=ORG,
            student_course_attempt_id=ATTEMPT, result_version=2,
            score=Decimal("9.00"), maximum_score=Decimal("10.00"),
            outcome="pass", recorded_by_employee_id=EMPLOYEE,
            supersedes_result_id=RESULT,
        ))
        session.commit()
        versions = session.scalars(select(CourseResult).where(
            CourseResult.student_course_attempt_id == ATTEMPT
        )).all()
        assert sorted(row.result_version for row in versions) == [1, 2]

    with Session(g3_engine) as session:
        session.add(CourseResult(
            course_result_id=uid(1603), organization_id=ORG,
            student_course_attempt_id=ATTEMPT, result_version=3,
            score=Decimal("11.00"), maximum_score=Decimal("10.00"),
            outcome="pass", recorded_by_employee_id=EMPLOYEE,
            supersedes_result_id=uid(1602),
        ))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    with Session(g3_engine) as session:
        old = session.get(CourseResult, RESULT)
        old.score = Decimal("7.00")
        with pytest.raises(DBAPIError):
            session.flush()


def test_freeze_snapshot_binds_to_the_original_student_term_group_context(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(AcademicYearFreeze(
            academic_year_freeze_id=uid(1701), organization_id=ORG,
            student_id=STUDENT, academic_year_id=YEAR,
            submitted_at=START, freeze_state="approved",
        ))
        session.flush()
        session.add(FreezeTermContext(
            freeze_term_context_id=uid(1702), organization_id=ORG,
            academic_year_freeze_id=uid(1701), student_id=STUDENT,
            academic_year_id=YEAR, student_term_enrollment_id=TERM_ENROLLMENT,
            academic_group_id=GROUP, academic_term_id=TERM,
        ))
        session.commit()

    with Session(g3_engine) as session:
        freeze = session.get(AcademicYearFreeze, uid(1701))
        freeze.freeze_state = "resumed"
        freeze.resumed_at = END
        session.commit()
        snapshot = session.get(FreezeTermContext, uid(1702))
        assert snapshot is not None and snapshot.academic_group_id == GROUP

    with Session(g3_engine) as session:
        session.add(AcademicYearFreeze(
            academic_year_freeze_id=uid(1703), organization_id=ORG,
            student_id=STUDENT, academic_year_id=YEAR,
            submitted_at=START, freeze_state="approved",
        ))
        session.flush()
        session.add(FreezeTermContext(
            freeze_term_context_id=uid(1704), organization_id=ORG,
            academic_year_freeze_id=uid(1703), student_id=STUDENT,
            academic_year_id=YEAR, student_term_enrollment_id=TERM_ENROLLMENT,
            academic_group_id=GROUP_2, academic_term_id=TERM,
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_course_withdrawal_is_separate_from_whole_year_freeze(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        enrollment = session.get(StudentCourseEnrollment, COURSE_ENROLLMENT)
        enrollment.enrollment_state = "withdrawn"
        enrollment.withdrawn_at = END
        session.commit()
        assert session.get(StudentCourseEnrollment, COURSE_ENROLLMENT) is not None
        assert session.scalar(select(AcademicYearFreeze.academic_year_freeze_id)) is None


def test_shared_lecture_accepts_multiple_offerings_only_at_same_study_level(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        rows = session.scalars(select(LectureSessionOffering).where(
            LectureSessionOffering.lecture_session_id == LECTURE
        )).all()
        assert len(rows) == 2
        # A second level and offering exist, but the shared LectureSession is Level 1.
        session.add(StudyLevel(
            study_level_id=uid(1801), organization_id=ORG,
            level_code="L2", name="Level 2", sequence_no=2, state="active",
        ))
        session.flush()
        session.add(CourseOffering(
            course_offering_id=uid(1802), organization_id=ORG,
            course_id=COURSE_2, academic_term_id=TERM,
            study_level_id=uid(1801), offering_code="IS101-L2", state="published",
        ))
        session.flush()
        session.add(LectureSessionOffering(
            organization_id=ORG, lecture_session_id=LECTURE,
            course_offering_id=uid(1802), study_level_id=uid(1801),
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_room_and_doctor_overlap_are_hard_database_conflicts(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        employee2 = _add_second_employee(session)
        # Different doctor, same room and overlapping time.
        session.add(_session_row(uid(1901), employee_id=employee2, start=START.replace(minute=30)))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    with Session(g3_engine) as session:
        employee2 = _add_second_employee(session)
        session.add(AcademicRoom(
            room_id=uid(1902), organization_id=ORG, branch_id=10,
            room_code="R-02", name="Room 2", capacity=40, room_state="active",
        ))
        session.flush()
        # Same doctor, different room and overlapping time.
        session.add(_session_row(uid(1903), room_id=uid(1902), start=START.replace(minute=30)))
        with pytest.raises(IntegrityError):
            session.flush()


def test_group_overlap_is_rejected_but_adjacent_slots_are_allowed(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        employee2 = _add_second_employee(session)
        session.add(AcademicRoom(
            room_id=uid(2001), organization_id=ORG, branch_id=10,
            room_code="R-03", name="Room 3", capacity=40, room_state="active",
        ))
        session.flush()
        overlap_start = START.replace(minute=15)
        overlapping = _session_row(uid(2002), room_id=uid(2001), employee_id=employee2, start=overlap_start)
        session.add(overlapping)
        session.flush()
        session.add(LectureSessionGroup(
            organization_id=ORG, lecture_session_id=uid(2002), academic_group_id=GROUP,
            study_level_id=LEVEL, scheduled_start_at=overlap_start, scheduled_end_at=END,
        ))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    with Session(g3_engine) as session:
        adjacent_start = END
        adjacent_end = END.replace(hour=11)
        # Same room and doctor; half-open time ranges allow exact adjacency.
        session.add(_session_row(uid(2004), room_id=ROOM, employee_id=EMPLOYEE, start=adjacent_start, end=adjacent_end))
        session.flush()
        session.add(LectureSessionGroup(
            organization_id=ORG, lecture_session_id=uid(2004), academic_group_id=GROUP,
            study_level_id=LEVEL, scheduled_start_at=adjacent_start, scheduled_end_at=adjacent_end,
        ))
        session.commit()


def test_room_capacity_is_checked_across_all_shared_offerings(g3_engine):
    seed_core(g3_engine, room_capacity=1)
    with Session(g3_engine) as session:
        session.add(StudentTermEnrollment(
            student_term_enrollment_id=uid(2101), organization_id=ORG,
            student_id=101, academic_term_id=TERM, academic_group_id=GROUP,
            enrollment_state="active", effective_from=START,
        ))
        session.commit()
    with g3_engine.connect() as conn:
        with pytest.raises(ValueError, match="capacity exceeded"):
            assert_session_capacity(conn, LECTURE)


def test_one_attendance_record_per_student_per_actual_session(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(LectureAttendance(
            lecture_attendance_id=uid(2201), organization_id=ORG,
            lecture_session_id=LECTURE, student_id=STUDENT,
            attendance_state="present", marked_at=START, attendance_source="test",
        ))
        session.flush()
        session.add(LectureAttendance(
            lecture_attendance_id=uid(2202), organization_id=ORG,
            lecture_session_id=LECTURE, student_id=STUDENT,
            attendance_state="late", marked_at=END, attendance_source="test",
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_concurrent_duplicate_attendance_race_has_one_winner(g3_engine):
    seed_core(g3_engine)
    barrier = Barrier(2)

    def insert_one(number: int) -> str:
        try:
            with g3_engine.begin() as conn:
                barrier.wait(timeout=10)
                conn.execute(insert(LectureAttendance).values(
                    lecture_attendance_id=uid(2300 + number),
                    organization_id=ORG, lecture_session_id=LECTURE, student_id=STUDENT,
                    attendance_state="present", marked_at=START, attendance_source="race-test",
                ))
            return "inserted"
        except IntegrityError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(insert_one, (1, 2)))
    assert sorted(outcomes) == ["conflict", "inserted"]


def test_concurrent_room_reservation_race_has_one_winner(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        _add_second_employee(session)
        _add_third_employee(session)
        session.add(AcademicRoom(
            room_id=uid(2501), organization_id=ORG, branch_id=10,
            room_code="R-RACE", name="Race Test Room", capacity=40, room_state="active",
        ))
        session.add_all([
            SchedulePlan(
                schedule_plan_id=uid(2502), organization_id=ORG, branch_id=10,
                academic_term_id=TERM, plan_version=2, plan_state="published",
                prepared_by_user_id=USER_2, approved_by_user_id=USER_3,
                prepared_at=START, approved_at=START, published_at=START,
            ),
            SchedulePlan(
                schedule_plan_id=uid(2503), organization_id=ORG, branch_id=10,
                academic_term_id=TERM, plan_version=3, plan_state="published",
                prepared_by_user_id=USER_2, approved_by_user_id=USER_3,
                prepared_at=START, approved_at=START, published_at=START,
            ),
        ])
        session.commit()
    barrier = Barrier(2)

    def reserve(number: int) -> str:
        for attempt in range(3):
            try:
                with g3_engine.begin() as conn:
                    if attempt == 0:
                        barrier.wait(timeout=10)
                    conn.execute(insert(ScheduleSlot).values(
                        schedule_slot_id=uid(2400 + number), organization_id=ORG,
                        schedule_plan_id=uid(2501 + number), branch_id=10,
                        academic_term_id=TERM, weekday=0,
                        local_start=time(9, 0), local_end=time(10, 0),
                        valid_from=date(2026, 9, 1), valid_to=date(2027, 7, 1),
                        responsible_employee_id=(EMPLOYEE_2 if number == 1 else EMPLOYEE_3),
                        room_id=uid(2501), slot_state="active",
                    ))
                return "inserted"
            except IntegrityError:
                return "conflict"
            except OperationalError as exc:
                sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None)
                if sqlstate != "40P01" or attempt == 2:
                    raise
                sleep(0.05 * (attempt + 1))
        raise AssertionError("room reservation retries exhausted unexpectedly")

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(reserve, (1, 2)))
    assert sorted(outcomes) == ["conflict", "inserted"]
