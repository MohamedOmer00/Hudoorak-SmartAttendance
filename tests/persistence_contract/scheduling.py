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
