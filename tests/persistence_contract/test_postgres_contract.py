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
    LEVEL, MEMBERSHIP, OFFERING, OFFERING_2, ORG, RESULT, ROOM, SCHEDULE_PLAN, SCHEDULE_SLOT, START, SPECIALIZATION, STUDENT,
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
            schedule_slot_id=SCHEDULE_SLOT, study_level_id=LEVEL, scheduled_start_at=overlap_start, scheduled_end_at=END,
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
            schedule_slot_id=SCHEDULE_SLOT, study_level_id=LEVEL, scheduled_start_at=adjacent_start, scheduled_end_at=adjacent_end,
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



def test_verified_contacts_are_globally_unique_and_primary_is_per_user_channel(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(IdentityUserContact(
            contact_id=uid(3001), user_id=USER, channel="email",
            display_value="User One <one@example.test>", canonical_value="one@example.test",
            verification_state="verified", verified_at=START, is_primary=True,
        ))
        session.commit()

    with Session(g3_engine) as session:
        session.add(IdentityUserContact(
            contact_id=uid(3002), user_id=USER_2, channel="email",
            display_value="Duplicate <one@example.test>", canonical_value="one@example.test",
            verification_state="verified", verified_at=START, is_primary=False,
        ))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    with Session(g3_engine) as session:
        session.add(IdentityUserContact(
            contact_id=uid(3003), user_id=USER, channel="email",
            display_value="Second address <two@example.test>", canonical_value="two@example.test",
            verification_state="verified", verified_at=START, is_primary=True,
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_pending_contact_does_not_reserve_verified_identity_or_be_primary(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add_all([
            IdentityUserContact(
                contact_id=uid(3011), user_id=USER, channel="phone",
                display_value="249000000001", canonical_value="+249000000001",
                verification_state="pending", is_primary=False,
            ),
            IdentityUserContact(
                contact_id=uid(3012), user_id=USER_2, channel="phone",
                display_value="249000000001", canonical_value="+249000000001",
                verification_state="pending", is_primary=False,
            ),
        ])
        session.commit()

    with Session(g3_engine) as session:
        session.add(IdentityUserContact(
            contact_id=uid(3013), user_id=USER, channel="phone",
            display_value="Unverified primary", canonical_value="+249000000002",
            verification_state="pending", is_primary=True,
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_calendar_override_intervals_cannot_overlap_for_same_branch(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(OrganizationCalendarSettings(
            organization_id=ORG, timezone_name="Africa/Khartoum",
            week_starts_on=0, policy_version="pilot-v1",
        ))
        session.add(BranchCalendarOverride(
            organization_id=ORG, branch_id=10, effective_from=date(2026, 9, 1),
            effective_to=date(2027, 1, 1), timezone_override="Africa/Khartoum",
            week_start_override=0, policy_version="pilot-v1",
        ))
        session.commit()

    with Session(g3_engine) as session:
        session.add(BranchCalendarOverride(
            organization_id=ORG, branch_id=10, effective_from=date(2026, 12, 1),
            effective_to=date(2027, 6, 1), timezone_override="UTC",
            week_start_override=1, policy_version="pilot-v2",
        ))
        with pytest.raises(IntegrityError):
            session.flush()

    with Session(g3_engine) as session:
        session.add(BranchCalendarOverride(
            organization_id=ORG, branch_id=10, effective_from=date(2027, 1, 1),
            effective_to=date(2027, 6, 1), timezone_override="UTC",
            week_start_override=1, policy_version="pilot-v2",
        ))
        session.commit()


def test_timezone_policy_accepts_iana_names_and_rejects_guesses(g3_engine):
    validate_iana_timezone_name("Africa/Khartoum")
    validate_iana_timezone_name("UTC")
    with pytest.raises(ValueError, match="Unknown IANA timezone"):
        validate_iana_timezone_name("Africa/NotARealCity")
    with pytest.raises(ValueError):
        validate_iana_timezone_name(" Africa/Khartoum ")


def test_academic_term_date_window_must_fit_parent_year(g3_engine):
    seed_core(g3_engine)
    with g3_engine.connect() as connection:
        with connection.begin():
            assert_term_within_year(
                connection, ORG, YEAR,
                date(2026, 9, 1), date(2027, 1, 31),
            )
            with pytest.raises(ValueError, match="must fit within"):
                assert_term_within_year(
                    connection, ORG, YEAR,
                    date(2026, 8, 1), date(2027, 1, 31),
                )
            with pytest.raises(ValueError, match="must fit within"):
                assert_term_within_year(
                    connection, ORG, YEAR,
                    date(2027, 1, 31), date(2027, 8, 1),
                )


def test_schedule_plan_requires_independent_approval_and_valid_lifecycle(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(SchedulePlan(
            schedule_plan_id=uid(3101), organization_id=ORG, branch_id=10,
            academic_term_id=TERM, plan_version=2, plan_state="published",
            prepared_by_user_id=USER_2, approved_by_user_id=USER_2,
            prepared_at=START, approved_at=START, published_at=START,
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_recurring_schedule_slot_rejects_doctor_and_room_collisions(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        _add_second_employee(session)
        # Same doctor, different room: the employee exclusion must reject it.
        session.add(AcademicRoom(
            room_id=uid(3201), organization_id=ORG, branch_id=10,
            room_code="R-SLOT-2", name="Slot Room 2", capacity=30, room_state="active",
        ))
        session.flush()
        session.add(ScheduleSlot(
            schedule_slot_id=uid(3202), organization_id=ORG,
            schedule_plan_id=SCHEDULE_PLAN, branch_id=10, academic_term_id=TERM, study_level_id=LEVEL,
            weekday=0, local_start=time(9, 30), local_end=time(10, 30),
            valid_from=date(2026, 9, 1), valid_to=date(2027, 7, 1),
            responsible_employee_id=EMPLOYEE, room_id=uid(3201), slot_state="active",
        ))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    with Session(g3_engine) as session:
        _add_second_employee(session)
        # Different doctor, same room: the room exclusion must reject it.
        session.add(ScheduleSlot(
            schedule_slot_id=uid(3203), organization_id=ORG,
            schedule_plan_id=SCHEDULE_PLAN, branch_id=10, academic_term_id=TERM, study_level_id=LEVEL,
            weekday=0, local_start=time(9, 30), local_end=time(10, 30),
            valid_from=date(2026, 9, 1), valid_to=date(2027, 7, 1),
            responsible_employee_id=EMPLOYEE_2, room_id=ROOM, slot_state="active",
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_recurring_slot_exactly_adjacent_period_is_allowed(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(ScheduleSlot(
            schedule_slot_id=uid(3211), organization_id=ORG,
            schedule_plan_id=SCHEDULE_PLAN, branch_id=10, academic_term_id=TERM, study_level_id=LEVEL,
            weekday=0, local_start=time(10, 0), local_end=time(11, 0),
            valid_from=date(2026, 9, 1), valid_to=date(2027, 7, 1),
            responsible_employee_id=EMPLOYEE, room_id=ROOM, slot_state="active",
        ))
        session.commit()


def test_schedule_publication_rejects_recurring_group_overlap(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        _add_second_employee(session)
        session.add(AcademicRoom(
            room_id=uid(3221), organization_id=ORG, branch_id=10,
            room_code="R-GROUP-2", name="Group Room 2", capacity=30, room_state="active",
        ))
        session.flush()
        plan_id = uid(3222)
        slot_id = uid(3223)
        session.add(SchedulePlan(
            schedule_plan_id=plan_id, organization_id=ORG, branch_id=10,
            academic_term_id=TERM, plan_version=2, plan_state="approved",
            prepared_by_user_id=USER_2, approved_by_user_id=USER_3,
            prepared_at=START, approved_at=START,
        ))
        session.flush()
        session.add(ScheduleSlot(
            schedule_slot_id=slot_id, organization_id=ORG,
            schedule_plan_id=plan_id, branch_id=10, academic_term_id=TERM, study_level_id=LEVEL,
            weekday=0, local_start=time(9, 30), local_end=time(10, 30),
            valid_from=date(2026, 9, 1), valid_to=date(2027, 7, 1),
            responsible_employee_id=EMPLOYEE_2, room_id=uid(3221), slot_state="active",
        ))
        session.flush()
        session.add(ScheduleSlotGroup(
            organization_id=ORG, schedule_slot_id=slot_id, academic_group_id=GROUP, study_level_id=LEVEL,
        ))
        session.commit()

    with g3_engine.begin() as connection:
        with pytest.raises(ValueError, match="AcademicGroup overlap"):
            publish_schedule_plan(connection, plan_id, USER_3, END)


def test_schedule_publication_succeeds_when_resource_rosters_do_not_overlap(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        _add_second_employee(session)
        session.add(AcademicRoom(
            room_id=uid(3231), organization_id=ORG, branch_id=10,
            room_code="R-NO-OVERLAP", name="No Overlap Room", capacity=30, room_state="active",
        ))
        session.flush()
        plan_id = uid(3232)
        slot_id = uid(3233)
        session.add(SchedulePlan(
            schedule_plan_id=plan_id, organization_id=ORG, branch_id=10,
            academic_term_id=TERM, plan_version=2, plan_state="approved",
            prepared_by_user_id=USER_2, approved_by_user_id=USER_3,
            prepared_at=START, approved_at=START,
        ))
        session.flush()
        session.add(ScheduleSlot(
            schedule_slot_id=slot_id, organization_id=ORG,
            schedule_plan_id=plan_id, branch_id=10, academic_term_id=TERM, study_level_id=LEVEL,
            weekday=1, local_start=time(9, 0), local_end=time(10, 0),
            valid_from=date(2026, 9, 1), valid_to=date(2027, 7, 1),
            responsible_employee_id=EMPLOYEE_2, room_id=uid(3231), slot_state="active",
        ))
        session.flush()
        session.add(ScheduleSlotGroup(
            organization_id=ORG, schedule_slot_id=slot_id, academic_group_id=GROUP_2, study_level_id=LEVEL,
        ))
        session.commit()

    with g3_engine.begin() as connection:
        publish_schedule_plan(connection, plan_id, USER_3, END)
        state = connection.execute(
            text("SELECT plan_state FROM academic.schedule_plans WHERE schedule_plan_id=:id"),
            {"id": plan_id},
        ).scalar_one()
        assert state == "published"


def test_student_progression_decisions_are_append_only(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(StudentProgressionDecision(
            progression_decision_id=uid(3301), organization_id=ORG,
            student_id=STUDENT, academic_year_id=YEAR, from_level_id=LEVEL,
            decision="retained", to_level_id=None,
            decided_by_employee_id=EMPLOYEE, decided_at=START,
            reason="Synthetic pilot review",
        ))
        session.commit()

    with Session(g3_engine) as session:
        decision = session.get(StudentProgressionDecision, uid(3301))
        decision.reason = "Changed after decision"
        with pytest.raises(DBAPIError):
            session.flush()


def test_freeze_course_context_is_exact_and_append_only(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(AcademicYearFreeze(
            academic_year_freeze_id=uid(3401), organization_id=ORG,
            student_id=STUDENT, academic_year_id=YEAR,
            submitted_at=START, freeze_state="approved",
        ))
        session.flush()
        session.add(FreezeCourseContext(
            freeze_course_context_id=uid(3402), organization_id=ORG,
            academic_year_freeze_id=uid(3401), student_id=STUDENT,
            academic_year_id=YEAR, student_course_enrollment_id=COURSE_ENROLLMENT,
            course_offering_id=OFFERING,
        ))
        session.commit()

    with Session(g3_engine) as session:
        context = session.get(FreezeCourseContext, uid(3402))
        context.course_offering_id = OFFERING_2
        with pytest.raises(DBAPIError):
            session.flush()


def test_teaching_assignment_has_only_one_current_primary_per_offering(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        _add_second_employee(session)
        first = AcademicTeachingAssignment(
            teaching_assignment_id=uid(3501), organization_id=ORG,
            course_offering_id=OFFERING, employee_id=EMPLOYEE,
            assignment_kind="primary", effective_from=START,
            assigned_by_user_id=USER, reason="Initial assignment",
        )
        session.add(first)
        session.commit()

    with Session(g3_engine) as session:
        session.add(AcademicTeachingAssignment(
            teaching_assignment_id=uid(3502), organization_id=ORG,
            course_offering_id=OFFERING, employee_id=EMPLOYEE_2,
            assignment_kind="primary", effective_from=END,
            assigned_by_user_id=USER_2, reason="Conflicting primary assignment",
        ))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    with Session(g3_engine) as session:
        first = session.get(AcademicTeachingAssignment, uid(3501))
        first.effective_to = END
        session.add(AcademicTeachingAssignment(
            teaching_assignment_id=uid(3503), organization_id=ORG,
            course_offering_id=OFFERING, employee_id=EMPLOYEE_2,
            assignment_kind="primary", effective_from=END,
            assigned_by_user_id=USER_2, reason="Replacement primary assignment",
        ))
        session.commit()


def test_attendance_course_context_supports_shared_offering_scores(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(StudentCourseEnrollment(
            student_course_enrollment_id=uid(3601), organization_id=ORG,
            student_term_enrollment_id=TERM_ENROLLMENT, student_id=STUDENT,
            academic_term_id=TERM, academic_group_id=GROUP,
            course_offering_id=OFFERING_2, enrollment_state="active",
        ))
        session.add(LectureAttendance(
            lecture_attendance_id=uid(3602), organization_id=ORG,
            lecture_session_id=LECTURE, student_id=STUDENT,
            attendance_state="present", marked_at=START, attendance_source="face",
        ))
        session.flush()
        session.add_all([
            AttendanceCourseContext(
                attendance_course_context_id=uid(3603), organization_id=ORG,
                lecture_attendance_id=uid(3602), student_id=STUDENT,
                student_course_enrollment_id=COURSE_ENROLLMENT, course_offering_id=OFFERING,
            ),
            AttendanceCourseContext(
                attendance_course_context_id=uid(3604), organization_id=ORG,
                lecture_attendance_id=uid(3602), student_id=STUDENT,
                student_course_enrollment_id=uid(3601), course_offering_id=OFFERING_2,
            ),
        ])
        session.flush()
        session.add(AttendanceScoringPolicy(
            attendance_scoring_policy_id=uid(3605), organization_id=ORG,
            course_offering_id=OFFERING, policy_version=1,
            effective_from=date(2026, 9, 1), maximum_points=Decimal("10.00"),
            created_by_employee_id=EMPLOYEE,
        ))
        session.flush()
        session.add(AttendanceScoringRule(
            attendance_scoring_rule_id=uid(3606), organization_id=ORG,
            attendance_scoring_policy_id=uid(3605), policy_version=1,
            attendance_state="present", awarded_points=Decimal("8.00"),
        ))
        session.flush()
        session.add(LectureAttendanceScore(
            lecture_attendance_score_id=uid(3607), organization_id=ORG,
            attendance_course_context_id=uid(3603), student_id=STUDENT,
            course_offering_id=OFFERING, attendance_scoring_policy_id=uid(3605),
            policy_version=1, attendance_state="present",
            awarded_points=Decimal("8.00"), maximum_points=Decimal("10.00"),
        ))
        session.commit()

    with Session(g3_engine) as session:
        score = session.get(LectureAttendanceScore, uid(3607))
        score.awarded_points = Decimal("9.00")
        with pytest.raises(DBAPIError):
            session.flush()


def test_notification_outbox_is_idempotent_per_organization_and_branch_scoped(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(NotificationOutbox(
            notification_id=uid(3701), organization_id=ORG, branch_id=10,
            recipient_user_id=USER, channel="email", template_key="attendance.reminder",
            payload_version=1, payload={"student_name": "Synthetic User", "message": "Reminder"},
            idempotency_key="reminder:student-100:2027-01-04",
            delivery_state="pending", attempt_count=0,
        ))
        session.commit()

    with Session(g3_engine) as session:
        session.add(NotificationOutbox(
            notification_id=uid(3702), organization_id=ORG, branch_id=10,
            recipient_user_id=USER_2, channel="whatsapp", template_key="attendance.reminder",
            payload_version=1, payload={"message": "Duplicate intent"},
            idempotency_key="reminder:student-100:2027-01-04",
            delivery_state="pending", attempt_count=0,
        ))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    with Session(g3_engine) as session:
        session.add(NotificationOutbox(
            notification_id=uid(3703), organization_id=2, branch_id=None,
            recipient_user_id=USER_2, channel="email", template_key="attendance.reminder",
            payload_version=1, payload={"message": "Separate tenant same key"},
            idempotency_key="reminder:student-100:2027-01-04",
            delivery_state="pending", attempt_count=0,
        ))
        session.commit()

    with Session(g3_engine) as session:
        session.add(NotificationOutbox(
            notification_id=uid(3704), organization_id=ORG, branch_id=20,
            recipient_user_id=USER, channel="email", template_key="attendance.reminder",
            payload_version=1, payload={"message": "Wrong branch owner"},
            idempotency_key="wrong-branch",
            delivery_state="pending", attempt_count=0,
        ))
        with pytest.raises(IntegrityError):
            session.flush()


def test_outbox_delivery_channel_state_and_attempts_are_validated(g3_engine):
    seed_core(g3_engine)
    with Session(g3_engine) as session:
        session.add(NotificationOutbox(
            notification_id=uid(3711), organization_id=ORG, branch_id=None,
            recipient_user_id=USER, channel="sms", template_key="attendance.reminder",
            payload_version=1, payload={"message": "Invalid channel"},
            idempotency_key="invalid-channel",
            delivery_state="pending", attempt_count=0,
        ))
        with pytest.raises(IntegrityError):
            session.flush()
