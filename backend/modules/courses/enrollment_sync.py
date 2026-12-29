from sqlalchemy import select

from backend.models.academic import StudentTermEnrollment
from backend.models.courses import CourseOffering, CourseOfferingGroup, StudentCourseEnrollment


def sync_course_enrollments(db, term_enrollment: StudentTermEnrollment) -> int:
    """Reconcile current course eligibility while preserving one historical row per offering."""
    if term_enrollment.status != "enrolled":
        return 0

    offering_ids = set(db.scalars(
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
    ).all())

    existing_rows = db.scalars(
        select(StudentCourseEnrollment).where(
            StudentCourseEnrollment.organization_id == term_enrollment.organization_id,
            StudentCourseEnrollment.branch_id == term_enrollment.branch_id,
            StudentCourseEnrollment.student_term_enrollment_id == term_enrollment.id,
        )
    ).all()
    existing_by_offering = {row.course_offering_id: row for row in existing_rows}

    # Keep old course rows, but mark them withdrawn when the current group is no
    # longer eligible. Shared offerings move to the target group only when that
    # group's CourseOfferingGroup link exists (as guaranteed by offering_ids).
    for offering_id, row in existing_by_offering.items():
        if offering_id in offering_ids:
            if row.academic_group_id != term_enrollment.academic_group_id:
                row.academic_group_id = term_enrollment.academic_group_id
            if row.status != "completed":
                row.status = "enrolled"
        elif row.status in {"enrolled", "frozen"}:
            row.status = "withdrawn"

    created = 0
    for offering_id in offering_ids - existing_by_offering.keys():
        db.add(StudentCourseEnrollment(
            organization_id=term_enrollment.organization_id,
            branch_id=term_enrollment.branch_id,
            academic_term_id=term_enrollment.academic_term_id,
            student_term_enrollment_id=term_enrollment.id,
            course_offering_id=offering_id,
            academic_group_id=term_enrollment.academic_group_id,
            status="enrolled",
        ))
        created += 1

    if created or existing_rows:
        db.flush()
    return created
