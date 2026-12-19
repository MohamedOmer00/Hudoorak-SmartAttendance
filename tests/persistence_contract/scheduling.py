"""Test-only invariants used by the G3 disposable persistence contract.

This module is deliberately not imported by the running FastAPI application.
"""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection


def assert_session_capacity(connection: Connection, lecture_session_id: UUID) -> tuple[int, int]:
    """Return (enrolled students, room capacity), rejecting over-capacity plans.

    Enrollment is counted once per student across all groups and shared
    course-offerings attached to the actual session.
    """
    row = connection.execute(
        text(
            """
            SELECT r.capacity,
                   COUNT(DISTINCT ste.student_id) AS enrolled_count
              FROM academic.lecture_sessions AS ls
              JOIN academic.rooms AS r
                ON r.organization_id = ls.organization_id
               AND r.room_id = ls.room_id
              JOIN academic.lecture_session_groups AS lsg
                ON lsg.organization_id = ls.organization_id
               AND lsg.lecture_session_id = ls.lecture_session_id
              JOIN academic.lecture_session_offerings AS lso
                ON lso.organization_id = ls.organization_id
               AND lso.lecture_session_id = ls.lecture_session_id
               AND lso.study_level_id = ls.study_level_id
              JOIN academic.course_offerings AS co
                ON co.organization_id = lso.organization_id
               AND co.course_offering_id = lso.course_offering_id
               AND co.study_level_id = lso.study_level_id
              JOIN academic.student_term_enrollments AS ste
                ON ste.organization_id = lsg.organization_id
               AND ste.academic_group_id = lsg.academic_group_id
               AND ste.academic_term_id = co.academic_term_id
             WHERE ls.lecture_session_id = :lecture_session_id
               AND ste.enrollment_state = 'active'
               AND ste.effective_to IS NULL
             GROUP BY r.capacity
            """
        ),
        {"lecture_session_id": lecture_session_id},
    ).one()
    capacity, enrolled_count = int(row.capacity), int(row.enrolled_count)
    if enrolled_count > capacity:
        raise ValueError(
            f"Lecture session capacity exceeded: {enrolled_count} enrolled for room capacity {capacity}."
        )
    return enrolled_count, capacity



def validate_iana_timezone_name(value: str) -> None:
    """Reject unknown timezone names; never infer one from the device/browser."""
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError("Timezone must be a non-empty canonical IANA name.")
    try:
        ZoneInfo(value)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown IANA timezone: {value!r}") from exc


def assert_term_within_year(
    connection: Connection,
    organization_id: int,
    academic_year_id: UUID,
    starts_on,
    ends_on,
) -> None:
    """Enforce AcademicTerm date bounds against its parent year transactionally."""
    row = connection.execute(
        text(
            """
            SELECT starts_on, ends_on
              FROM academic.academic_years
             WHERE organization_id = :organization_id
               AND academic_year_id = :academic_year_id
            FOR KEY SHARE
            """
        ),
        {"organization_id": organization_id, "academic_year_id": academic_year_id},
    ).one_or_none()
    if row is None:
        raise ValueError("The referenced AcademicYear does not exist in this Organization.")
    if starts_on >= ends_on or starts_on < row.starts_on or ends_on > row.ends_on:
        raise ValueError("AcademicTerm dates must fit within the parent AcademicYear interval.")


def validate_schedule_plan(connection: Connection, schedule_plan_id: UUID) -> None:
    """Check Group and actual Student-roster overlap for recurring active slots.

    Doctor and Room overlap are also guarded by PostgreSQL exclusion constraints.
    This function compares the target plan with every active slot in the same
    Organization so that separately prepared Branch plans are considered.
    Call it inside the same transaction that locks and publishes the plan.
    """
    target = connection.execute(
        text(
            """
            SELECT organization_id
              FROM academic.schedule_plans
             WHERE schedule_plan_id = :schedule_plan_id
             FOR UPDATE
            """
        ),
        {"schedule_plan_id": schedule_plan_id},
    ).scalar_one_or_none()
    if target is None:
        raise ValueError("SchedulePlan was not found.")
    organization_id = int(target)
    # One transaction-level mutex per Organization prevents two independent
    # plan-publication transactions from validating the same roster snapshot
    # and publishing conflicting slots concurrently.
    connection.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended('hudoorak:schedule-publish:' || CAST(:org_id AS text), 0))"),
        {"org_id": organization_id},
    )
    rows = connection.execute(
        text(
            """
            SELECT s.schedule_slot_id,
                   s.schedule_plan_id,
                   s.branch_id,
                   s.academic_term_id,
                   s.weekday,
                   s.local_start,
                   s.local_end,
                   s.valid_from,
                   s.valid_to,
                   s.responsible_employee_id,
                   s.room_id,
                   COALESCE(
                       array_agg(DISTINCT sg.academic_group_id)
                       FILTER (WHERE sg.academic_group_id IS NOT NULL),
                       ARRAY[]::uuid[]
                   ) AS group_ids,
                   COALESCE(
                       array_agg(DISTINCT ste.student_id)
                       FILTER (WHERE ste.student_id IS NOT NULL),
                       ARRAY[]::integer[]
                   ) AS student_ids
              FROM academic.schedule_slots AS s
              LEFT JOIN academic.schedule_slot_groups AS sg
                ON sg.organization_id = s.organization_id
               AND sg.schedule_slot_id = s.schedule_slot_id
              LEFT JOIN academic.student_term_enrollments AS ste
                ON ste.organization_id = sg.organization_id
               AND ste.academic_group_id = sg.academic_group_id
               AND ste.academic_term_id = s.academic_term_id
               AND ste.enrollment_state = 'active'
               AND ste.effective_to IS NULL
             WHERE s.organization_id = :organization_id
               AND s.slot_state = 'active'
             GROUP BY s.schedule_slot_id
            """
        ),
        {"organization_id": organization_id},
    ).mappings().all()

    target_rows = [r for r in rows if r["schedule_plan_id"] == schedule_plan_id]
    if not target_rows:
        raise ValueError("SchedulePlan has no active ScheduleSlots to validate.")

    def dates_overlap(left, right) -> bool:
        return max(left["valid_from"], right["valid_from"]) <= min(left["valid_to"], right["valid_to"])

    def times_overlap(left, right) -> bool:
        return max(left["local_start"], right["local_start"]) < min(left["local_end"], right["local_end"])

    for left in target_rows:
        for right in rows:
            if left["schedule_slot_id"] == right["schedule_slot_id"]:
                continue
            if left["weekday"] != right["weekday"] or not dates_overlap(left, right) or not times_overlap(left, right):
                continue
            shared_groups = set(left["group_ids"]) & set(right["group_ids"])
            shared_students = set(left["student_ids"]) & set(right["student_ids"])
            if shared_groups:
                raise ValueError(
                    f"AcademicGroup overlap between recurring slots "
                    f"{left['schedule_slot_id']} and {right['schedule_slot_id']}."
                )
            if shared_students:
                raise ValueError(
                    f"Student roster overlap between recurring slots "
                    f"{left['schedule_slot_id']} and {right['schedule_slot_id']}."
                )



def publish_schedule_plan(
    connection: Connection,
    schedule_plan_id: UUID,
    approved_by_user_id: UUID,
    published_at,
) -> None:
    """Atomically validate and publish an already-approved plan.

    Callers must run this function inside the same database transaction used
    for publication. A per-Organization advisory transaction lock serializes
    competing schedule publication attempts.
    """
    plan = connection.execute(
        text(
            """
            SELECT organization_id, plan_state, prepared_by_user_id,
                   approved_by_user_id, approved_at
              FROM academic.schedule_plans
             WHERE schedule_plan_id = :schedule_plan_id
             FOR UPDATE
            """
        ),
        {"schedule_plan_id": schedule_plan_id},
    ).mappings().one_or_none()
    if plan is None:
        raise ValueError("SchedulePlan was not found.")
    if plan["plan_state"] != "approved":
        raise ValueError("Only an approved SchedulePlan can be published.")
    if plan["approved_by_user_id"] != approved_by_user_id or plan["approved_at"] is None:
        raise ValueError("Publication requires the recorded independent approver.")
    if plan["prepared_by_user_id"] == approved_by_user_id:
        raise ValueError("The preparer cannot approve or publish their own SchedulePlan.")

    validate_schedule_plan(connection, schedule_plan_id)
    connection.execute(
        text(
            """
            UPDATE academic.schedule_plans
               SET plan_state = 'published',
                   published_at = :published_at
             WHERE schedule_plan_id = :schedule_plan_id
            """
        ),
        {"published_at": published_at, "schedule_plan_id": schedule_plan_id},
    )
