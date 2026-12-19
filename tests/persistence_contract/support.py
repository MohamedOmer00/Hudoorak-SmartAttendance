"""Synthetic records and helpers for the G3 contract tests."""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from tests.persistence_contract.models import (
    AcademicCourse, AcademicGroup, AcademicRoom, AcademicTerm, AcademicYear,
    CourseOffering, CourseOfferingGroup, CourseResult, IdentityEmployee,
    IdentityMembership, IdentityUser, LectureAttendance, LectureSession,
    LectureSessionGroup, LectureSessionOffering, PublicBranch,
    PublicOrganization, PublicStudent, Specialization, StudentCourseAttempt,
    SchedulePlan, ScheduleSlot, ScheduleSlotCourseOffering, ScheduleSlotGroup,
    StudentCourseEnrollment, StudentTermEnrollment, StudyLevel,
)

ORG = 1
BRANCH = 10
STUDENT = 100
USER = UUID("00000000-0000-0000-0000-000000000001")
USER_2 = UUID("00000000-0000-0000-0000-000000000002")
USER_3 = UUID("00000000-0000-0000-0000-000000000003")
MEMBERSHIP = UUID("00000000-0000-0000-0000-000000000101")
EMPLOYEE = UUID("00000000-0000-0000-0000-000000000201")
EMPLOYEE_2 = UUID("00000000-0000-0000-0000-000000000202")
EMPLOYEE_3 = UUID("00000000-0000-0000-0000-000000000203")
YEAR = UUID("00000000-0000-0000-0000-000000000301")
TERM = UUID("00000000-0000-0000-0000-000000000401")
LEVEL = UUID("00000000-0000-0000-0000-000000000501")
SPECIALIZATION = UUID("00000000-0000-0000-0000-000000000601")
GROUP = UUID("00000000-0000-0000-0000-000000000701")
GROUP_2 = UUID("00000000-0000-0000-0000-000000000702")
COURSE = UUID("00000000-0000-0000-0000-000000000801")
COURSE_2 = UUID("00000000-0000-0000-0000-000000000802")
OFFERING = UUID("00000000-0000-0000-0000-000000000901")
OFFERING_2 = UUID("00000000-0000-0000-0000-000000000902")
TERM_ENROLLMENT = UUID("00000000-0000-0000-0000-000000001001")
COURSE_ENROLLMENT = UUID("00000000-0000-0000-0000-000000001101")
ATTEMPT = UUID("00000000-0000-0000-0000-000000001201")
RESULT = UUID("00000000-0000-0000-0000-000000001301")
ROOM = UUID("00000000-0000-0000-0000-000000001401")
LECTURE = UUID("00000000-0000-0000-0000-000000001501")
LECTURE_2 = UUID("00000000-0000-0000-0000-000000001502")
SCHEDULE_PLAN = UUID("00000000-0000-0000-0000-000000001601")
SCHEDULE_SLOT = UUID("00000000-0000-0000-0000-000000001701")

START = datetime(2027, 1, 4, 9, 0, tzinfo=timezone.utc)
END = datetime(2027, 1, 4, 10, 0, tzinfo=timezone.utc)


def uid(number: int) -> UUID:
    return UUID(f"00000000-0000-0000-0000-{number:012x}")


def seed_core(engine, *, room_capacity: int = 40) -> dict:
    """Create one fully synthetic tenant and one valid academic/lecture slice."""
    with Session(engine) as session:
        session.add_all([
            PublicOrganization(id=ORG, name="Synthetic University", code="SYN-1", status="active"),
            PublicOrganization(id=2, name="Other Synthetic University", code="SYN-2", status="active"),
        ])
        session.flush()
        session.add_all([
            PublicBranch(id=BRANCH, organization_id=ORG, name="Main", code="MAIN", status="active"),
            PublicBranch(id=20, organization_id=2, name="Other", code="OTHER", status="active"),
            PublicStudent(id=STUDENT, organization_id=ORG, branch_id=BRANCH, student_code="S-100", full_name="Student One", status="active"),
            PublicStudent(id=101, organization_id=ORG, branch_id=BRANCH, student_code="S-101", full_name="Student Two", status="active"),
            PublicStudent(id=102, organization_id=ORG, branch_id=None, student_code="S-102", full_name="Unassigned Student", status="active"),
            PublicStudent(id=200, organization_id=2, branch_id=20, student_code="S-200", full_name="Other Tenant Student", status="active"),
            IdentityUser(user_id=USER, account_state="active", credential_version=1),
            IdentityUser(user_id=USER_2, account_state="active", credential_version=1),
            IdentityUser(user_id=USER_3, account_state="active", credential_version=1),
        ])
        session.flush()
        session.add_all([
            IdentityMembership(
                membership_id=MEMBERSHIP, user_id=USER, organization_id=ORG,
                scope_type="branch", branch_id=BRANCH, membership_state="active",
            ),
            IdentityEmployee(
                employee_id=EMPLOYEE, organization_id=ORG, user_id=USER,
                employee_reference="EMP-1", employment_state="active",
            ),
            AcademicYear(
                academic_year_id=YEAR, organization_id=ORG, year_code="2026-27",
                name="2026/2027", starts_on=date(2026, 9, 1), ends_on=date(2027, 7, 1),
                state="open",
            ),
            StudyLevel(
                study_level_id=LEVEL, organization_id=ORG, level_code="L1",
                name="Level 1", sequence_no=1, state="active",
            ),
            Specialization(
                specialization_id=SPECIALIZATION, organization_id=ORG,
                specialization_code="IT", name="Information Technology", state="active",
            ),
        ])
        session.flush()
        session.add_all([
            AcademicTerm(
                academic_term_id=TERM, organization_id=ORG, academic_year_id=YEAR,
                term_code="T1", name="First Term", sequence_no=1,
                starts_on=date(2026, 9, 1), ends_on=date(2027, 1, 31), state="open",
            ),
            AcademicGroup(
                academic_group_id=GROUP, organization_id=ORG, study_level_id=LEVEL,
                specialization_id=SPECIALIZATION, cohort_key="2026-IT-L1",
                display_name="IT — Level 1 — 2026", state="active",
            ),
            AcademicGroup(
                academic_group_id=GROUP_2, organization_id=ORG, study_level_id=LEVEL,
                specialization_id=SPECIALIZATION, cohort_key="2026-IT-L1-B",
                display_name="IT — Level 1 — Group B", state="active",
            ),
            AcademicCourse(course_id=COURSE, organization_id=ORG, course_code="CS101", title="Programming Basics", state="active"),
            AcademicCourse(course_id=COURSE_2, organization_id=ORG, course_code="IS101", title="Information Systems Basics", state="active"),
        ])
        session.flush()
        session.add_all([
            CourseOffering(
                course_offering_id=OFFERING, organization_id=ORG, course_id=COURSE,
                academic_term_id=TERM, study_level_id=LEVEL, offering_code="CS101-T1", state="published",
            ),
            CourseOffering(
                course_offering_id=OFFERING_2, organization_id=ORG, course_id=COURSE_2,
                academic_term_id=TERM, study_level_id=LEVEL, offering_code="IS101-T1", state="published",
            ),
            StudentTermEnrollment(
                student_term_enrollment_id=TERM_ENROLLMENT, organization_id=ORG,
                student_id=STUDENT, academic_term_id=TERM, academic_group_id=GROUP,
                enrollment_state="active", effective_from=START,
            ),
            AcademicRoom(
                room_id=ROOM, organization_id=ORG, branch_id=BRANCH,
                room_code="R-01", name="Room 1", capacity=room_capacity, room_state="active",
            ),
        ])
        session.flush()
        session.add(SchedulePlan(
            schedule_plan_id=SCHEDULE_PLAN, organization_id=ORG, branch_id=BRANCH,
            academic_term_id=TERM, plan_version=1, plan_state="published",
            prepared_by_user_id=USER_2, approved_by_user_id=USER_3,
            prepared_at=START, approved_at=START, published_at=START,
        ))
        session.flush()
        session.add(ScheduleSlot(
            schedule_slot_id=SCHEDULE_SLOT, organization_id=ORG,
            schedule_plan_id=SCHEDULE_PLAN, branch_id=BRANCH, academic_term_id=TERM, study_level_id=LEVEL,
            weekday=0, local_start=time(9, 0), local_end=time(10, 0),
            valid_from=date(2026, 9, 1), valid_to=date(2027, 7, 1),
            responsible_employee_id=EMPLOYEE, room_id=ROOM, slot_state="active",
        ))
        session.flush()
        session.add_all([
            ScheduleSlotCourseOffering(organization_id=ORG, schedule_slot_id=SCHEDULE_SLOT, course_offering_id=OFFERING, study_level_id=LEVEL),
            ScheduleSlotCourseOffering(organization_id=ORG, schedule_slot_id=SCHEDULE_SLOT, course_offering_id=OFFERING_2, study_level_id=LEVEL),
            ScheduleSlotGroup(organization_id=ORG, schedule_slot_id=SCHEDULE_SLOT, academic_group_id=GROUP, study_level_id=LEVEL),
            CourseOfferingGroup(organization_id=ORG, course_offering_id=OFFERING, academic_group_id=GROUP),
            CourseOfferingGroup(organization_id=ORG, course_offering_id=OFFERING_2, academic_group_id=GROUP),
            StudentCourseEnrollment(
                student_course_enrollment_id=COURSE_ENROLLMENT, organization_id=ORG,
                student_term_enrollment_id=TERM_ENROLLMENT, student_id=STUDENT,
                academic_term_id=TERM, academic_group_id=GROUP, course_offering_id=OFFERING,
                enrollment_state="active",
            ),
        ])
        session.flush()
        session.add_all([
            StudentCourseAttempt(
                student_course_attempt_id=ATTEMPT, organization_id=ORG,
                student_course_enrollment_id=COURSE_ENROLLMENT, attempt_no=1,
                attempt_state="completed", started_at=START, completed_at=END,
            ),
        ])
        session.flush()
        session.add(
            CourseResult(
                course_result_id=RESULT, organization_id=ORG, student_course_attempt_id=ATTEMPT,
                result_version=1, score=Decimal("8.00"), maximum_score=Decimal("10.00"),
                outcome="pass", recorded_by_employee_id=EMPLOYEE,
            )
        )
        session.flush()
        session.add(
            LectureSession(
                lecture_session_id=LECTURE, organization_id=ORG,
                schedule_slot_id=SCHEDULE_SLOT, schedule_plan_id=SCHEDULE_PLAN,
                branch_id=BRANCH, study_level_id=LEVEL,
                responsible_employee_id=EMPLOYEE, room_id=ROOM,
                scheduled_start_at=START, scheduled_end_at=END, session_state="scheduled",
            )
        )
        session.flush()
        session.add_all([
            LectureSessionOffering(organization_id=ORG, lecture_session_id=LECTURE, course_offering_id=OFFERING, schedule_slot_id=SCHEDULE_SLOT, study_level_id=LEVEL),
            LectureSessionOffering(organization_id=ORG, lecture_session_id=LECTURE, course_offering_id=OFFERING_2, schedule_slot_id=SCHEDULE_SLOT, study_level_id=LEVEL),
            LectureSessionGroup(
                organization_id=ORG, lecture_session_id=LECTURE, academic_group_id=GROUP,
                schedule_slot_id=SCHEDULE_SLOT, study_level_id=LEVEL, scheduled_start_at=START, scheduled_end_at=END,
            ),
        ])
        session.commit()
    return {"organization_id": ORG, "branch_id": BRANCH, "student_id": STUDENT}
