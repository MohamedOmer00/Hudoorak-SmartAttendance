from __future__ import annotations

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base
from .base import TimestampMixin


class Course(TimestampMixin, Base):
    """Institution-wide course catalogue entry; offerings are branch/term-specific."""
    __tablename__ = "courses"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_courses_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_courses_org_id"),
        ForeignKeyConstraint(["organization_id", "department_id"], ["departments.organization_id", "departments.id"], ondelete="RESTRICT", name="fk_courses_department_scope"),
        CheckConstraint("status IN ('active', 'inactive', 'archived')", name="ck_courses_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))


class CourseOffering(TimestampMixin, Base):
    """One delivery of a catalogue course to a specialization/level in a branch and term."""
    __tablename__ = "course_offerings"
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_course_offerings_org_branch_id"),
        UniqueConstraint("organization_id", "branch_id", "academic_term_id", "id", name="uq_course_offerings_org_branch_term_id"),
        UniqueConstraint("organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "id", name="uq_course_offerings_stage_scope"),
        UniqueConstraint("organization_id", "branch_id", "academic_term_id", "specialization_id", "study_level_id", "course_id", name="uq_course_offerings_academic_context"),
        ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], ondelete="RESTRICT", name="fk_course_offerings_branch_scope"),
        ForeignKeyConstraint(["organization_id", "academic_term_id"], ["academic_terms.organization_id", "academic_terms.id"], ondelete="RESTRICT", name="fk_course_offerings_term_scope"),
        ForeignKeyConstraint(["organization_id", "academic_year_id", "academic_stage_id", "academic_term_id"], ["academic_terms.organization_id", "academic_terms.academic_year_id", "academic_terms.academic_stage_id", "academic_terms.id"], ondelete="RESTRICT", name="fk_course_offerings_term_stage_scope"),
        ForeignKeyConstraint(["organization_id", "specialization_id"], ["specializations.organization_id", "specializations.id"], ondelete="RESTRICT", name="fk_course_offerings_specialization_scope"),
        ForeignKeyConstraint(["organization_id", "specialization_id", "study_level_id"], ["study_levels.organization_id", "study_levels.specialization_id", "study_levels.id"], ondelete="RESTRICT", name="fk_course_offerings_level_scope"),
        ForeignKeyConstraint(["organization_id", "specialization_id", "academic_stage_id", "study_level_id"], ["study_levels.organization_id", "study_levels.specialization_id", "study_levels.academic_stage_id", "study_levels.id"], ondelete="RESTRICT", name="fk_course_offerings_level_stage_scope"),
        ForeignKeyConstraint(["organization_id", "course_id"], ["courses.organization_id", "courses.id"], ondelete="RESTRICT", name="fk_course_offerings_course_scope"),
        CheckConstraint("status IN ('planned', 'active', 'closed', 'cancelled')", name="ck_course_offerings_status"),
        CheckConstraint(
            "((academic_year_id IS NULL AND academic_stage_id IS NULL) OR "
            "(academic_year_id IS NOT NULL AND academic_stage_id IS NOT NULL))",
            name="ck_course_offerings_year_stage_pair",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_term_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_year_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    academic_stage_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    course_id: Mapped[int] = mapped_column(nullable=False, index=True)
    specialization_id: Mapped[int] = mapped_column(nullable=False, index=True)
    study_level_id: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'planned'"))


class CourseOfferingGroup(Base):
    """Groups eligible to study a specific course offering."""
    __tablename__ = "course_offering_groups"
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", "academic_term_id", "course_offering_id", "academic_group_id", name="uq_course_offering_groups_link"),
        UniqueConstraint("organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "course_offering_id", "academic_group_id", name="uq_course_offering_groups_stage_link"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "course_offering_id"], ["course_offerings.organization_id", "course_offerings.branch_id", "course_offerings.academic_term_id", "course_offerings.id"], ondelete="RESTRICT", name="fk_course_offering_groups_offering_scope"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "course_offering_id"], ["course_offerings.organization_id", "course_offerings.branch_id", "course_offerings.academic_year_id", "course_offerings.academic_stage_id", "course_offerings.academic_term_id", "course_offerings.id"], ondelete="RESTRICT", name="fk_course_offering_groups_offering_stage_scope"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_group_id"], ["academic_groups.organization_id", "academic_groups.branch_id", "academic_groups.id"], ondelete="RESTRICT", name="fk_course_offering_groups_group_scope"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_group_id"], ["academic_groups.organization_id", "academic_groups.branch_id", "academic_groups.academic_year_id", "academic_groups.academic_stage_id", "academic_groups.id"], ondelete="RESTRICT", name="fk_course_offering_groups_group_year_stage_scope"),
        CheckConstraint(
            "((academic_year_id IS NULL AND academic_stage_id IS NULL) OR "
            "(academic_year_id IS NOT NULL AND academic_stage_id IS NOT NULL))",
            name="ck_course_offering_groups_year_stage_pair",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_term_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_year_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    academic_stage_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    course_offering_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_group_id: Mapped[int] = mapped_column(nullable=False, index=True)


class StudentCourseEnrollment(TimestampMixin, Base):
    """Historical link between a student's term enrollment and a specific course offering."""
    __tablename__ = "student_course_enrollments"
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_student_course_enrollments_org_branch_id"),
        UniqueConstraint("organization_id", "branch_id", "student_term_enrollment_id", "course_offering_id", "academic_group_id", name="uq_student_course_enrollments_term_offering_group"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "student_term_enrollment_id"], ["student_term_enrollments.organization_id", "student_term_enrollments.branch_id", "student_term_enrollments.academic_term_id", "student_term_enrollments.id"], ondelete="RESTRICT", name="fk_student_course_enrollments_term_scope"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "student_term_enrollment_id"], ["student_term_enrollments.organization_id", "student_term_enrollments.branch_id", "student_term_enrollments.academic_year_id", "student_term_enrollments.academic_stage_id", "student_term_enrollments.academic_term_id", "student_term_enrollments.id"], ondelete="RESTRICT", name="fk_student_course_enrollments_term_stage_scope"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "course_offering_id", "academic_group_id"], ["course_offering_groups.organization_id", "course_offering_groups.branch_id", "course_offering_groups.academic_term_id", "course_offering_groups.course_offering_id", "course_offering_groups.academic_group_id"], ondelete="RESTRICT", name="fk_student_course_enrollments_eligible_group"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "course_offering_id", "academic_group_id"], ["course_offering_groups.organization_id", "course_offering_groups.branch_id", "course_offering_groups.academic_year_id", "course_offering_groups.academic_stage_id", "course_offering_groups.academic_term_id", "course_offering_groups.course_offering_id", "course_offering_groups.academic_group_id"], ondelete="RESTRICT", name="fk_student_course_enrollments_eligible_stage_group"),
        CheckConstraint("status IN ('enrolled', 'withdrawn', 'completed')", name="ck_student_course_enrollments_status"),
        CheckConstraint(
            "((academic_year_id IS NULL AND academic_stage_id IS NULL) OR "
            "(academic_year_id IS NOT NULL AND academic_stage_id IS NOT NULL))",
            name="ck_student_course_enrollments_year_stage_pair",
        ),
        CheckConstraint(
            "withdrawal_reason IS NULL OR (status = 'withdrawn' AND "
            "withdrawal_reason IN ('group_transfer', 'manual', 'administrative'))",
            name="ck_student_course_enrollments_withdrawal_reason",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_term_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_year_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    academic_stage_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    student_term_enrollment_id: Mapped[int] = mapped_column(nullable=False, index=True)
    course_offering_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_group_id: Mapped[int] = mapped_column(nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'enrolled'"))
    withdrawal_reason: Mapped[str | None] = mapped_column(String(30), nullable=True)


class StudentCourseEnrollmentEvent(Base):
    """Append-only audit trail for course-link withdrawal/reactivation."""
    __tablename__ = "student_course_enrollment_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "student_course_enrollment_id"],
            ["student_course_enrollments.organization_id", "student_course_enrollments.branch_id", "student_course_enrollments.id"],
            ondelete="RESTRICT",
            name="fk_student_course_enrollment_events_enrollment_scope",
        ),
        CheckConstraint(
            "action IN ('withdrawn_for_group_transfer', 'reactivated_after_group_return')",
            name="ck_student_course_enrollment_events_action",
        ),
        CheckConstraint("from_status IN ('enrolled', 'withdrawn')", name="ck_student_course_enrollment_events_from_status"),
        CheckConstraint("to_status IN ('enrolled', 'withdrawn')", name="ck_student_course_enrollment_events_to_status"),
        Index("ix_student_course_enrollment_events_enrollment", "student_course_enrollment_id"),
        Index("ix_student_course_enrollment_events_org", "organization_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(nullable=False)
    branch_id: Mapped[int] = mapped_column(nullable=False)
    student_course_enrollment_id: Mapped[int] = mapped_column(nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    from_status: Mapped[str] = mapped_column(String(20), nullable=False)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    academic_group_id: Mapped[int] = mapped_column(nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    occurred_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class LectureSession(TimestampMixin, Base):
    """One actual lecture meeting, which may serve several course offerings."""
    __tablename__ = "lecture_sessions"
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_lecture_sessions_org_branch_id"),
        UniqueConstraint("organization_id", "branch_id", "academic_term_id", "id", name="uq_lecture_sessions_org_branch_term_id"),
        ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], ondelete="RESTRICT", name="fk_lecture_sessions_branch_scope"),
        ForeignKeyConstraint(["organization_id", "academic_term_id"], ["academic_terms.organization_id", "academic_terms.id"], ondelete="RESTRICT", name="fk_lecture_sessions_term_scope"),
        CheckConstraint("status IN ('scheduled', 'completed', 'cancelled')", name="ck_lecture_sessions_status"),
        CheckConstraint("ends_at > starts_at", name="ck_lecture_sessions_dates"),
        ForeignKeyConstraint(["organization_id", "branch_id", "instructor_employee_id"], ["employees.organization_id", "employees.branch_id", "employees.id"], ondelete="RESTRICT", name="fk_lecture_sessions_instructor_scope"),
        ForeignKeyConstraint(["organization_id", "branch_id", "room_id"], ["rooms.organization_id", "rooms.branch_id", "rooms.id"], ondelete="RESTRICT", name="fk_lecture_sessions_room_scope"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_term_id: Mapped[int] = mapped_column(nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    starts_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    instructor_employee_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    room_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'scheduled'"))


class LectureSessionOffering(Base):
    """Associates an actual lecture session with one or more course offerings."""
    __tablename__ = "lecture_session_offerings"
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", "lecture_session_id", "course_offering_id", name="uq_lecture_session_offerings_link"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "lecture_session_id"], ["lecture_sessions.organization_id", "lecture_sessions.branch_id", "lecture_sessions.academic_term_id", "lecture_sessions.id"], ondelete="RESTRICT", name="fk_lecture_session_offerings_session_scope"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "course_offering_id"], ["course_offerings.organization_id", "course_offerings.branch_id", "course_offerings.academic_term_id", "course_offerings.id"], ondelete="RESTRICT", name="fk_lecture_session_offerings_offering_scope"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_term_id: Mapped[int] = mapped_column(nullable=False, index=True)
    lecture_session_id: Mapped[int] = mapped_column(nullable=False, index=True)
    course_offering_id: Mapped[int] = mapped_column(nullable=False, index=True)


class LectureAttendance(Base):
    """Unique attendance fact per student term enrollment and actual lecture session."""
    __tablename__ = "lecture_attendance"
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", "lecture_session_id", "student_term_enrollment_id", name="uq_lecture_attendance_session_student"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "lecture_session_id"], ["lecture_sessions.organization_id", "lecture_sessions.branch_id", "lecture_sessions.academic_term_id", "lecture_sessions.id"], ondelete="RESTRICT", name="fk_lecture_attendance_session_scope"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "student_term_enrollment_id"], ["student_term_enrollments.organization_id", "student_term_enrollments.branch_id", "student_term_enrollments.academic_term_id", "student_term_enrollments.id"], ondelete="RESTRICT", name="fk_lecture_attendance_enrollment_scope"),
        CheckConstraint("status IN ('present', 'late', 'excused')", name="ck_lecture_attendance_status"),
        CheckConstraint("source IN ('face', 'manual', 'device')", name="ck_lecture_attendance_source"),
        ForeignKeyConstraint(["biometric_consent_id"], ["biometric_consents.id"], ondelete="RESTRICT", name="fk_lecture_attendance_biometric_consent"),
        Index("ix_lecture_attendance_capture_device", "organization_id", "branch_id", "capture_device_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_term_id: Mapped[int] = mapped_column(nullable=False, index=True)
    lecture_session_id: Mapped[int] = mapped_column(nullable=False, index=True)
    student_term_enrollment_id: Mapped[int] = mapped_column(nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    marked_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    recorded_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    biometric_consent_id: Mapped[int | None] = mapped_column(nullable=True)
    # Snapshot identifier only: intentionally not an FK because consent withdrawal
    # hard-deletes the stored embedding while attendance/audit history is retained.
    face_embedding_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    capture_device_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pad_decision: Mapped[str | None] = mapped_column(String(20), nullable=True)
    pad_provider: Mapped[str | None] = mapped_column(String(100), nullable=True)
    pad_model_version: Mapped[str | None] = mapped_column(String(120), nullable=True)
    recognition_provider: Mapped[str | None] = mapped_column(String(100), nullable=True)
    recognition_model_version: Mapped[str | None] = mapped_column(String(120), nullable=True)
    face_similarity: Mapped[float | None] = mapped_column(nullable=True)
