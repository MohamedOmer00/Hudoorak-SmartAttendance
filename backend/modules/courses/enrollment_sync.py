from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from backend.models.academic import StudentTermEnrollment
from backend.models.courses import (
    CourseOffering,
    CourseOfferingGroup,
    StudentCourseEnrollment,
    StudentCourseEnrollmentEvent,
)


def record_course_enrollment_event(
    db,
    enrollment: StudentCourseEnrollment,
    *,
    action: str,
    from_status: str,
    to_status: str,
    reason: str,
    actor_id: str | None,
) -> None:
    db.add(StudentCourseEnrollmentEvent(
        organization_id=enrollment.organization_id,
        branch_id=enrollment.branch_id,
        student_course_enrollment_id=enrollment.id,
        action=action,
        from_status=from_status,
        to_status=to_status,
        academic_group_id=enrollment.academic_group_id,
        reason=reason,
        actor_id=actor_id,
        occurred_at=datetime.now(timezone.utc),
    ))


def sync_course_enrollments(
    db,
    term_enrollment: StudentTermEnrollment,
    *,
    actor_id: str | None = None,
) -> int:
    """Synchronize current group links without discarding course-enrolment history.

    Only a withdrawal explicitly caused by a group transfer can be reactivated.
    Withdrawn rows with no recognized reason, or with another reason, remain
    withdrawn and are never silently treated as missing links.
    """
    if term_enrollment.status != "enrolled":
        return 0

    offering_ids = db.scalars(
        select(CourseOfferingGroup.course_offering_id)
        .join(
            CourseOffering,
            (CourseOffering.id == CourseOfferingGroup.course_offering_id)
            & (CourseOffering.organization_id == CourseOfferingGroup.organization_id)
            & (CourseOffering.branch_id == CourseOfferingGroup.branch_id)
            & (CourseOffering.academic_term_id == CourseOfferingGroup.academic_term_id),
        )
        .where(
            CourseOfferingGroup.organization_id == term_enrollment.organization_id,
            CourseOfferingGroup.branch_id == term_enrollment.branch_id,
            CourseOfferingGroup.academic_term_id == term_enrollment.academic_term_id,
            CourseOfferingGroup.academic_group_id == term_enrollment.academic_group_id,
            CourseOffering.status.in_({"planned", "active"}),
        )
    ).all()
    if not offering_ids:
        return 0

    existing_rows = db.scalars(
        select(StudentCourseEnrollment).where(
            StudentCourseEnrollment.organization_id == term_enrollment.organization_id,
            StudentCourseEnrollment.branch_id == term_enrollment.branch_id,
            StudentCourseEnrollment.student_term_enrollment_id == term_enrollment.id,
            StudentCourseEnrollment.academic_group_id == term_enrollment.academic_group_id,
            StudentCourseEnrollment.course_offering_id.in_(offering_ids),
        )
    ).all()
    existing = {row.course_offering_id: row for row in existing_rows}

    synchronized = 0
    for offering_id in offering_ids:
        prior = existing.get(offering_id)
        if prior is not None:
            if prior.status == "withdrawn" and prior.withdrawal_reason == "group_transfer":
                prior.status = "enrolled"
                prior.withdrawal_reason = None
                record_course_enrollment_event(
                    db,
                    prior,
                    action="reactivated_after_group_return",
                    from_status="withdrawn",
                    to_status="enrolled",
                    reason="إعادة تفعيل رابط المقرر بعد عودة الطالب صراحةً إلى المجموعة السابقة.",
                    actor_id=actor_id,
                )
                synchronized += 1
            continue

        db.add(StudentCourseEnrollment(
            organization_id=term_enrollment.organization_id,
            branch_id=term_enrollment.branch_id,
            academic_term_id=term_enrollment.academic_term_id,
            academic_year_id=term_enrollment.academic_year_id,
            academic_stage_id=term_enrollment.academic_stage_id,
            student_term_enrollment_id=term_enrollment.id,
            course_offering_id=offering_id,
            academic_group_id=term_enrollment.academic_group_id,
            status="enrolled",
        ))
        synchronized += 1

    if synchronized:
        db.flush()
    return synchronized
