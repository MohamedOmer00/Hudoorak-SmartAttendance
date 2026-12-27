from sqlalchemy import select

from backend.models.academic import StudentTermEnrollment
from backend.models.courses import CourseOffering, CourseOfferingGroup, StudentCourseEnrollment


def sync_course_enrollments(db, term_enrollment: StudentTermEnrollment) -> int:
    """Create missing course links for the current group without rewriting history."""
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
    existing = set(db.scalars(
        select(StudentCourseEnrollment.course_offering_id).where(
            StudentCourseEnrollment.organization_id == term_enrollment.organization_id,
            StudentCourseEnrollment.branch_id == term_enrollment.branch_id,
            StudentCourseEnrollment.student_term_enrollment_id == term_enrollment.id,
            StudentCourseEnrollment.academic_group_id == term_enrollment.academic_group_id,
            StudentCourseEnrollment.course_offering_id.in_(offering_ids),
        )
    ).all())
    created = 0
    for offering_id in offering_ids:
        if offering_id in existing:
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
        created += 1
    if created:
        db.flush()
    return created
