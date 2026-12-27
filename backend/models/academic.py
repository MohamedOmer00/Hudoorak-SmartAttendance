from __future__ import annotations

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, Text,
    UniqueConstraint, Date, text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base
from .base import TimestampMixin


class Faculty(TimestampMixin, Base):
    __tablename__ = "faculties"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_faculties_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_faculties_org_id_id"),
        CheckConstraint("status IN ('active', 'inactive')", name="ck_faculties_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))
    departments: Mapped[list["Department"]] = relationship(back_populates="faculty")


class Department(TimestampMixin, Base):
    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_departments_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_departments_org_id"),
        ForeignKeyConstraint(["organization_id", "faculty_id"], ["faculties.organization_id", "faculties.id"], ondelete="RESTRICT", name="fk_departments_faculty_scope"),
        CheckConstraint("status IN ('active', 'inactive')", name="ck_departments_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    faculty_id: Mapped[int] = mapped_column(nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))
    faculty: Mapped["Faculty"] = relationship(back_populates="departments")
    specializations: Mapped[list["Specialization"]] = relationship(back_populates="department")
    academic_stages: Mapped[list["AcademicStage"]] = relationship(back_populates="department")


class Specialization(TimestampMixin, Base):
    __tablename__ = "specializations"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_specializations_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_specializations_org_id"),
        UniqueConstraint("organization_id", "department_id", "id", name="uq_specializations_org_department_id"),
        ForeignKeyConstraint(["organization_id", "department_id"], ["departments.organization_id", "departments.id"], ondelete="RESTRICT", name="fk_specializations_department_scope"),
        CheckConstraint("status IN ('active', 'inactive')", name="ck_specializations_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))
    department: Mapped["Department"] = relationship(back_populates="specializations")


class AcademicStage(TimestampMixin, Base):
    """Stable department-scoped study stage reused across academic years."""
    __tablename__ = "academic_stages"
    __table_args__ = (
        UniqueConstraint("organization_id", "department_id", "code", name="uq_academic_stages_department_code"),
        UniqueConstraint("organization_id", "department_id", "sequence_no", name="uq_academic_stages_department_sequence"),
        UniqueConstraint("organization_id", "department_id", "id", name="uq_academic_stages_department_id"),
        UniqueConstraint("organization_id", "id", name="uq_academic_stages_org_id"),
        ForeignKeyConstraint(["organization_id", "department_id"], ["departments.organization_id", "departments.id"], ondelete="RESTRICT", name="fk_academic_stages_department_scope"),
        CheckConstraint("sequence_no > 0", name="ck_academic_stages_sequence"),
        CheckConstraint("status IN ('active', 'inactive')", name="ck_academic_stages_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sequence_no: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))
    department: Mapped["Department"] = relationship(back_populates="academic_stages")


class AcademicCalendarLock(Base):
    """Transaction row used to serialize term allocation for one stage/year pair."""
    __tablename__ = "academic_calendar_locks"
    __table_args__ = (
        UniqueConstraint("organization_id", "academic_year_id", "academic_stage_id", name="uq_academic_calendar_locks_pair"),
        ForeignKeyConstraint(["organization_id", "academic_year_id"], ["academic_years.organization_id", "academic_years.id"], ondelete="RESTRICT", name="fk_academic_calendar_locks_year_scope"),
        ForeignKeyConstraint(["organization_id", "academic_stage_id"], ["academic_stages.organization_id", "academic_stages.id"], ondelete="RESTRICT", name="fk_academic_calendar_locks_stage_scope"),
        CheckConstraint("lock_version >= 0", name="ck_academic_calendar_locks_version"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_year_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_stage_id: Mapped[int] = mapped_column(nullable=False, index=True)
    lock_version: Mapped[int] = mapped_column(nullable=False, server_default=text("0"))


class AcademicYear(TimestampMixin, Base):
    __tablename__ = "academic_years"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_academic_years_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_academic_years_org_id"),
        CheckConstraint("status IN ('planned', 'active', 'frozen', 'completed')", name="ck_academic_years_status"),
        CheckConstraint("ends_on > starts_on", name="ck_academic_years_dates"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    starts_on: Mapped[object] = mapped_column(Date, nullable=False)
    ends_on: Mapped[object] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'planned'"))
    terms: Mapped[list["AcademicTerm"]] = relationship(back_populates="academic_year")


class AcademicTerm(TimestampMixin, Base):
    __tablename__ = "academic_terms"
    __table_args__ = (
        Index(
            "uq_academic_terms_year_stage_code",
            "academic_year_id", "academic_stage_id", "code",
            unique=True,
            postgresql_where=text("academic_stage_id IS NOT NULL"),
            sqlite_where=text("academic_stage_id IS NOT NULL"),
        ),
        Index(
            "uq_academic_terms_legacy_year_code",
            "academic_year_id", "code",
            unique=True,
            postgresql_where=text("academic_stage_id IS NULL"),
            sqlite_where=text("academic_stage_id IS NULL"),
        ),
        UniqueConstraint("organization_id", "id", name="uq_academic_terms_org_id"),
        UniqueConstraint("organization_id", "academic_year_id", "academic_stage_id", "id", name="uq_academic_terms_org_year_stage_id"),
        ForeignKeyConstraint(["organization_id", "academic_year_id"], ["academic_years.organization_id", "academic_years.id"], ondelete="RESTRICT", name="fk_academic_terms_year_scope"),
        ForeignKeyConstraint(["organization_id", "academic_stage_id"], ["academic_stages.organization_id", "academic_stages.id"], ondelete="RESTRICT", name="fk_academic_terms_stage_scope"),
        CheckConstraint("status IN ('planned', 'active', 'frozen', 'completed')", name="ck_academic_terms_status"),
        CheckConstraint("ends_on > starts_on", name="ck_academic_terms_dates"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    academic_year_id: Mapped[int] = mapped_column(nullable=False)
    academic_stage_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    starts_on: Mapped[object] = mapped_column(Date, nullable=False)
    ends_on: Mapped[object] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'planned'"))
    academic_year: Mapped["AcademicYear"] = relationship(back_populates="terms")
    academic_stage: Mapped["AcademicStage | None"] = relationship(overlaps="academic_year,terms")


class StudyLevel(TimestampMixin, Base):
    __tablename__ = "study_levels"
    __table_args__ = (
        UniqueConstraint("organization_id", "specialization_id", "code", name="uq_study_levels_specialization_code"),
        UniqueConstraint("organization_id", "specialization_id", "id", name="uq_study_levels_org_specialization_id"),
        UniqueConstraint("organization_id", "specialization_id", "academic_stage_id", name="uq_study_levels_specialization_stage"),
        ForeignKeyConstraint(["organization_id", "department_id", "specialization_id"], ["specializations.organization_id", "specializations.department_id", "specializations.id"], ondelete="RESTRICT", name="fk_study_levels_department_specialization_scope"),
        ForeignKeyConstraint(["organization_id", "department_id", "academic_stage_id"], ["academic_stages.organization_id", "academic_stages.department_id", "academic_stages.id"], ondelete="RESTRICT", name="fk_study_levels_department_stage_scope"),
        UniqueConstraint("organization_id", "specialization_id", "academic_stage_id", "id", name="uq_study_levels_org_spec_stage_id"),
        ForeignKeyConstraint(["organization_id", "specialization_id"], ["specializations.organization_id", "specializations.id"], ondelete="RESTRICT", name="fk_study_levels_specialization_scope"),
        ForeignKeyConstraint(["organization_id", "academic_stage_id"], ["academic_stages.organization_id", "academic_stages.id"], ondelete="RESTRICT", name="fk_study_levels_stage_scope"),
        CheckConstraint("status IN ('active', 'inactive')", name="ck_study_levels_status"),
        CheckConstraint("sequence_no > 0", name="ck_study_levels_sequence"),
        CheckConstraint(
            "((department_id IS NULL AND academic_stage_id IS NULL) OR "
            "(department_id IS NOT NULL AND academic_stage_id IS NOT NULL))",
            name="ck_study_levels_stage_scope_pair",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    specialization_id: Mapped[int] = mapped_column(nullable=False)
    department_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    academic_stage_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    sequence_no: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))


class AcademicGroup(TimestampMixin, Base):
    __tablename__ = "academic_groups"
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", "academic_year_id", "specialization_id", "study_level_id", "code", name="uq_academic_groups_context_code"),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_academic_groups_org_branch_id"),
        UniqueConstraint("organization_id", "branch_id", "academic_stage_id", "id", name="uq_academic_groups_org_branch_stage_id"),
        UniqueConstraint("organization_id", "branch_id", "academic_year_id", "academic_stage_id", "id", name="uq_academic_groups_org_branch_year_stage_id"),
        ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], ondelete="RESTRICT", name="fk_academic_groups_branch_scope"),
        ForeignKeyConstraint(["organization_id", "academic_year_id"], ["academic_years.organization_id", "academic_years.id"], ondelete="RESTRICT", name="fk_academic_groups_year_scope"),
        ForeignKeyConstraint(["organization_id", "specialization_id"], ["specializations.organization_id", "specializations.id"], ondelete="RESTRICT", name="fk_academic_groups_specialization_scope"),
        ForeignKeyConstraint(["organization_id", "specialization_id", "study_level_id"], ["study_levels.organization_id", "study_levels.specialization_id", "study_levels.id"], ondelete="RESTRICT", name="fk_academic_groups_level_scope"),
        ForeignKeyConstraint(["organization_id", "academic_stage_id"], ["academic_stages.organization_id", "academic_stages.id"], ondelete="RESTRICT", name="fk_academic_groups_stage_scope"),
        ForeignKeyConstraint(["organization_id", "specialization_id", "academic_stage_id", "study_level_id"], ["study_levels.organization_id", "study_levels.specialization_id", "study_levels.academic_stage_id", "study_levels.id"], ondelete="RESTRICT", name="fk_academic_groups_level_stage_scope"),
        CheckConstraint("status IN ('active', 'inactive', 'archived')", name="ck_academic_groups_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_year_id: Mapped[int] = mapped_column(nullable=False)
    specialization_id: Mapped[int] = mapped_column(nullable=False)
    study_level_id: Mapped[int] = mapped_column(nullable=False)
    academic_stage_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))


class StudentTermEnrollment(TimestampMixin, Base):
    __tablename__ = "student_term_enrollments"
    __table_args__ = (
        Index("uq_student_term_enrollments_org_branch_id", "organization_id", "branch_id", "id", unique=True),
        Index("uq_student_term_enrollments_org_branch_term_id", "organization_id", "branch_id", "academic_term_id", "id", unique=True),
        UniqueConstraint("organization_id", "branch_id", "academic_year_id", "academic_stage_id", "id", name="uq_student_term_enrollments_year_stage_scope"),
        UniqueConstraint("organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "id", name="uq_student_term_enrollments_year_stage_term_scope"),
        UniqueConstraint("organization_id", "student_id", "academic_term_id", name="uq_student_term_enrollments_student_term"),
        ForeignKeyConstraint(["organization_id", "branch_id", "student_id"], ["students.organization_id", "students.branch_id", "students.id"], ondelete="RESTRICT", name="fk_student_term_enrollments_student_scope"),
        ForeignKeyConstraint(["organization_id", "academic_term_id"], ["academic_terms.organization_id", "academic_terms.id"], ondelete="RESTRICT", name="fk_student_term_enrollments_term_scope"),
        ForeignKeyConstraint(["organization_id", "academic_year_id", "academic_stage_id", "academic_term_id"], ["academic_terms.organization_id", "academic_terms.academic_year_id", "academic_terms.academic_stage_id", "academic_terms.id"], ondelete="RESTRICT", name="fk_student_term_enrollments_term_stage_scope"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_group_id"], ["academic_groups.organization_id", "academic_groups.branch_id", "academic_groups.id"], ondelete="RESTRICT", name="fk_student_term_enrollments_group_scope"),
        ForeignKeyConstraint(["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_group_id"], ["academic_groups.organization_id", "academic_groups.branch_id", "academic_groups.academic_year_id", "academic_groups.academic_stage_id", "academic_groups.id"], ondelete="RESTRICT", name="fk_student_term_enrollments_group_year_stage_scope"),
        CheckConstraint("status IN ('enrolled', 'frozen', 'withdrawn', 'completed')", name="ck_student_term_enrollments_status"),
        CheckConstraint(
            "((academic_year_id IS NULL AND academic_stage_id IS NULL) OR "
            "(academic_year_id IS NOT NULL AND academic_stage_id IS NOT NULL))",
            name="ck_student_term_enrollments_year_stage_pair",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(nullable=False, index=True)
    student_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_term_id: Mapped[int] = mapped_column(nullable=False, index=True)
    academic_year_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    academic_stage_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    academic_group_id: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'enrolled'"))


class StudentEnrollmentStatusEvent(Base):
    """Append-only history for enrollment suspension, resumption and explicit transfers."""
    __tablename__ = "student_enrollment_status_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "enrollment_id"],
            ["student_term_enrollments.organization_id", "student_term_enrollments.branch_id", "student_term_enrollments.id"],
            ondelete="RESTRICT",
            name="fk_enrollment_events_enrollment_scope",
        ),
        CheckConstraint("action IN ('suspend', 'resume', 'transfer')", name="ck_enrollment_events_action"),
        Index("ix_student_enrollment_status_events_org", "organization_id"),
        Index("ix_student_enrollment_status_events_branch", "branch_id"),
        Index("ix_student_enrollment_status_events_enrollment", "enrollment_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(nullable=False)
    branch_id: Mapped[int] = mapped_column(nullable=False)
    enrollment_id: Mapped[int] = mapped_column(nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    from_status: Mapped[str] = mapped_column(String(20), nullable=False)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    from_group_id: Mapped[int] = mapped_column(nullable=False)
    to_group_id: Mapped[int] = mapped_column(nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class AcademicHistoricalMappingBatch(Base):
    """Preview record and two-person approval state for historical scope mapping."""
    __tablename__ = "academic_historical_mapping_batches"
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_academic_historical_mapping_batches_scope_id"),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_academic_historical_mapping_batches_branch_scope",
        ),
        CheckConstraint(
            "status IN ('ready', 'blocked', 'applied', 'stale')",
            name="ck_academic_historical_mapping_batches_status",
        ),
        CheckConstraint(
            "reviewed_by IS NULL OR reviewed_by <> created_by",
            name="ck_academic_historical_mapping_batches_two_person",
        ),
        Index("ix_academic_historical_mapping_batches_org_branch", "organization_id", "branch_id"),
        Index("ix_academic_historical_mapping_batches_status", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(nullable=False, index=True)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    mapping_payload: Mapped[str] = mapped_column(Text, nullable=False)
    preview_payload: Mapped[str] = mapped_column(Text, nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    mapped_rows: Mapped[int] = mapped_column(nullable=False, server_default=text("0"))
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    reviewed_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)
    applied_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AcademicHistoricalMappingEvent(Base):
    """Append-only audit record for each historical row mapped by an approved batch."""
    __tablename__ = "academic_historical_mapping_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "batch_id"],
            ["academic_historical_mapping_batches.organization_id", "academic_historical_mapping_batches.branch_id", "academic_historical_mapping_batches.id"],
            ondelete="RESTRICT",
            name="fk_academic_historical_mapping_events_batch_scope",
        ),
        UniqueConstraint(
            "batch_id", "source_table", "source_id",
            name="uq_academic_historical_mapping_events_source",
        ),
        CheckConstraint(
            "source_table IN ('study_levels', 'academic_terms', 'academic_groups', "
            "'student_term_enrollments', 'course_offerings', 'course_offering_groups', "
            "'student_course_enrollments')",
            name="ck_academic_historical_mapping_events_source",
        ),
        Index("ix_academic_historical_mapping_events_batch", "batch_id"),
        Index("ix_academic_historical_mapping_events_org", "organization_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(nullable=False, index=True)
    batch_id: Mapped[int] = mapped_column(nullable=False)
    source_table: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[int] = mapped_column(nullable=False)
    before_values: Mapped[str] = mapped_column(Text, nullable=False)
    after_values: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
