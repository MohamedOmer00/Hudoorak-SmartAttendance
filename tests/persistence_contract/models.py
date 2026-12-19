"""Isolated SQLAlchemy 2.x mappings for the G3 disposable PostgreSQL contract.

These mappings are intentionally separate from backend.database.Base and from
Alembic's active metadata. They describe a synthetic test database only.
"""
from __future__ import annotations

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKeyConstraint,
    Index, Integer, LargeBinary, Numeric, SmallInteger, String, Text, Time,
    UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import Uuid


class G3Base(DeclarativeBase):
    """Metadata isolated from the live attendance prototype."""


class PublicOrganization(G3Base):
    __tablename__ = "organizations"
    __table_args__ = (
        UniqueConstraint("code", name="uq_g3_public_organizations_code"),
        CheckConstraint(
            "status IN ('active', 'inactive', 'suspended')",
            name="ck_g3_public_organizations_status",
        ),
        {"schema": "public"},
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))


class PublicBranch(G3Base):
    __tablename__ = "branches"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id"], ["public.organizations.id"],
            name="fk_g3_public_branches_organization", ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id", name="uq_g3_public_branches_org_id"),
        UniqueConstraint("organization_id", "code", name="uq_g3_public_branches_org_code"),
        CheckConstraint(
            "status IN ('active', 'inactive', 'suspended')",
            name="ck_g3_public_branches_status",
        ),
        {"schema": "public"},
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))


class PublicStudent(G3Base):
    __tablename__ = "students"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id"], ["public.organizations.id"],
            name="fk_g3_public_students_organization", ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["public.branches.organization_id", "public.branches.id"],
            name="fk_g3_public_students_branch_org", ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id", name="uq_g3_public_students_org_id"),
        UniqueConstraint("organization_id", "student_code", name="uq_g3_public_students_org_code"),
        CheckConstraint(
            "status IN ('active', 'inactive', 'graduated', 'suspended')",
            name="ck_g3_public_students_status",
        ),
        Index("ix_g3_public_students_org_status", "organization_id", "status"),
        {"schema": "public"},
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    branch_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    student_code: Mapped[str] = mapped_column(String(64), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))


class IdentityUser(G3Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "account_state IN ('pending', 'active', 'suspended', 'disabled')",
            name="ck_g3_identity_users_state",
        ),
        CheckConstraint("credential_version > 0", name="ck_g3_identity_users_credential_version"),
        {"schema": "identity"},
    )
    user_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    account_state: Mapped[str] = mapped_column(String(16), nullable=False)
    credential_version: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("1"))
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    suspended_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))
    disabled_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))


class IdentityMembership(G3Base):
    __tablename__ = "memberships"
    __table_args__ = (
        ForeignKeyConstraint(["user_id"], ["identity.users.user_id"], name="fk_g3_memberships_user", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id"], ["public.organizations.id"], name="fk_g3_memberships_organization", ondelete="RESTRICT"),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["public.branches.organization_id", "public.branches.id"],
            name="fk_g3_memberships_branch_org", ondelete="RESTRICT",
        ),
        UniqueConstraint("user_id", "membership_id", name="uq_g3_memberships_user_pair"),
        CheckConstraint("scope_type IN ('organization', 'branch')", name="ck_g3_memberships_scope_type"),
        CheckConstraint("membership_state IN ('pending', 'active', 'suspended', 'ended')", name="ck_g3_memberships_state"),
        CheckConstraint(
            "(scope_type = 'organization' AND branch_id IS NULL) OR "
            "(scope_type = 'branch' AND branch_id IS NOT NULL)",
            name="ck_g3_memberships_scope_shape",
        ),
        CheckConstraint(
            "(membership_state = 'ended' AND ended_at IS NOT NULL) OR "
            "(membership_state <> 'ended' AND ended_at IS NULL)",
            name="ck_g3_memberships_ended_at",
        ),
        Index(
            "uq_g3_memberships_active_org_scope", "user_id", "organization_id",
            unique=True, postgresql_where=text("scope_type = 'organization' AND ended_at IS NULL"),
        ),
        Index(
            "uq_g3_memberships_active_branch_scope", "user_id", "organization_id", "branch_id",
            unique=True, postgresql_where=text("scope_type = 'branch' AND ended_at IS NULL"),
        ),
        {"schema": "identity"},
    )
    membership_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    user_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    branch_id: Mapped[int | None] = mapped_column(Integer)
    membership_state: Mapped[str] = mapped_column(String(12), nullable=False)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    ended_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))


class IdentitySession(G3Base):
    __tablename__ = "sessions"
    __table_args__ = (
        ForeignKeyConstraint(["user_id"], ["identity.users.user_id"], name="fk_g3_sessions_user", ondelete="RESTRICT"),
        ForeignKeyConstraint(
            ["user_id", "selected_membership_id"],
            ["identity.memberships.user_id", "identity.memberships.membership_id"],
            name="fk_g3_sessions_user_membership", ondelete="RESTRICT",
        ),
        UniqueConstraint("session_secret_digest", name="uq_g3_sessions_secret_digest"),
        CheckConstraint("octet_length(session_secret_digest) = 32", name="ck_g3_sessions_secret_digest_len"),
        CheckConstraint("octet_length(csrf_token_digest) = 32", name="ck_g3_sessions_csrf_digest_len"),
        CheckConstraint("credential_version > 0 AND context_version >= 0 AND secret_version > 0", name="ck_g3_sessions_versions"),
        CheckConstraint(
            "selected_context_kind IN ('none', 'tenant_membership', 'platform')",
            name="ck_g3_sessions_context_kind",
        ),
        CheckConstraint(
            "(selected_context_kind = 'tenant_membership' AND selected_membership_id IS NOT NULL) OR "
            "(selected_context_kind IN ('none', 'platform') AND selected_membership_id IS NULL)",
            name="ck_g3_sessions_context_shape",
        ),
        CheckConstraint(
            "(revoked_at IS NULL AND revocation_reason IS NULL) OR "
            "(revoked_at IS NOT NULL AND revocation_reason IS NOT NULL)",
            name="ck_g3_sessions_revocation_pair",
        ),
        CheckConstraint("issued_at < absolute_expires_at AND idle_expires_at <= absolute_expires_at", name="ck_g3_sessions_expiry"),
        {"schema": "identity"},
    )
    session_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    user_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    session_secret_digest: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    csrf_token_digest: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    credential_version: Mapped[int] = mapped_column(BigInteger, nullable=False)
    selected_context_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    selected_membership_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True))
    context_version: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    session_policy_version: Mapped[str] = mapped_column(String(40), nullable=False)
    issued_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    last_activity_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    idle_expires_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    absolute_expires_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    last_reauthenticated_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))
    last_secret_rotated_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    secret_version: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("1"))
    revoked_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))
    revocation_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class StudentIdentityLink(G3Base):
    __tablename__ = "student_identity_links"
    __table_args__ = (
        ForeignKeyConstraint(["user_id"], ["identity.users.user_id"], name="fk_g3_student_link_user", ondelete="RESTRICT"),
        ForeignKeyConstraint(
            ["organization_id", "student_id"],
            ["public.students.organization_id", "public.students.id"],
            name="fk_g3_student_link_student", ondelete="RESTRICT",
        ),
        CheckConstraint("link_state IN ('pending', 'active', 'revoked')", name="ck_g3_student_link_state"),
        CheckConstraint(
            "(link_state = 'active' AND linked_at IS NOT NULL AND revoked_at IS NULL) OR "
            "(link_state = 'pending' AND linked_at IS NULL AND revoked_at IS NULL) OR "
            "(link_state = 'revoked' AND revoked_at IS NOT NULL)",
            name="ck_g3_student_link_lifecycle",
        ),
        Index(
            "uq_g3_student_link_active_student", "organization_id", "student_id",
            unique=True, postgresql_where=text("link_state = 'active' AND revoked_at IS NULL"),
        ),
        Index(
            "uq_g3_student_link_active_user", "organization_id", "user_id",
            unique=True, postgresql_where=text("link_state = 'active' AND revoked_at IS NULL"),
        ),
        {"schema": "identity"},
    )
    student_identity_link_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    student_id: Mapped[int] = mapped_column(Integer, nullable=False)
    user_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    link_state: Mapped[str] = mapped_column(String(12), nullable=False)
    linked_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class IdentityEmployee(G3Base):
    __tablename__ = "employees"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id"], ["public.organizations.id"], name="fk_g3_employees_org", ondelete="RESTRICT"),
        ForeignKeyConstraint(["user_id"], ["identity.users.user_id"], name="fk_g3_employees_user", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "employee_id", name="uq_g3_employees_org_id"),
        UniqueConstraint("organization_id", "user_id", name="uq_g3_employees_org_user"),
        CheckConstraint("employment_state IN ('active', 'inactive', 'suspended', 'ended')", name="ck_g3_employees_state"),
        {"schema": "identity"},
    )
    employee_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    user_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    employee_reference: Mapped[str | None] = mapped_column(String(80))
    employment_state: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class AcademicYear(G3Base):
    __tablename__ = "academic_years"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id"], ["public.organizations.id"], name="fk_g3_year_org", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "academic_year_id", name="uq_g3_year_org_id"),
        UniqueConstraint("organization_id", "year_code", name="uq_g3_year_code"),
        CheckConstraint("starts_on < ends_on", name="ck_g3_year_dates"),
        CheckConstraint("state IN ('draft', 'open', 'frozen', 'closed')", name="ck_g3_year_state"),
        {"schema": "academic"},
    )
    academic_year_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    year_code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    starts_on: Mapped[object] = mapped_column(Date, nullable=False)
    ends_on: Mapped[object] = mapped_column(Date, nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)


class AcademicTerm(G3Base):
    __tablename__ = "academic_terms"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "academic_year_id"],
            ["academic.academic_years.organization_id", "academic.academic_years.academic_year_id"],
            name="fk_g3_term_year_org", ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "academic_term_id", name="uq_g3_term_org_id"),
        UniqueConstraint("organization_id", "academic_term_id", "academic_year_id", name="uq_g3_term_year_tuple"),
        UniqueConstraint("organization_id", "academic_year_id", "term_code", name="uq_g3_term_code"),
        UniqueConstraint("organization_id", "academic_year_id", "sequence_no", name="uq_g3_term_sequence"),
        CheckConstraint("starts_on < ends_on", name="ck_g3_term_dates"),
        CheckConstraint("sequence_no > 0", name="ck_g3_term_sequence"),
        {"schema": "academic"},
    )
    academic_term_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    academic_year_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    term_code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    sequence_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    starts_on: Mapped[object] = mapped_column(Date, nullable=False)
    ends_on: Mapped[object] = mapped_column(Date, nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'open'"))


class StudyLevel(G3Base):
    __tablename__ = "study_levels"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id"], ["public.organizations.id"], name="fk_g3_level_org", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "study_level_id", name="uq_g3_level_org_id"),
        UniqueConstraint("organization_id", "level_code", name="uq_g3_level_code"),
        CheckConstraint("sequence_no > 0", name="ck_g3_level_sequence"),
        {"schema": "academic"},
    )
    study_level_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    level_code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    sequence_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)


class Specialization(G3Base):
    __tablename__ = "specializations"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id"], ["public.organizations.id"], name="fk_g3_spec_org", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "specialization_id", name="uq_g3_spec_org_id"),
        UniqueConstraint("organization_id", "specialization_code", name="uq_g3_spec_code"),
        {"schema": "academic"},
    )
    specialization_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    specialization_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)


class AcademicGroup(G3Base):
    __tablename__ = "academic_groups"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "study_level_id"], ["academic.study_levels.organization_id", "academic.study_levels.study_level_id"], name="fk_g3_group_level", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "specialization_id"], ["academic.specializations.organization_id", "academic.specializations.specialization_id"], name="fk_g3_group_specialization", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "academic_group_id", name="uq_g3_group_org_id"),
        UniqueConstraint("organization_id", "academic_group_id", "study_level_id", name="uq_g3_group_level_tuple"),
        UniqueConstraint("organization_id", "study_level_id", "specialization_id", "cohort_key", name="uq_g3_group_context"),
        CheckConstraint("state IN ('active', 'inactive', 'archived')", name="ck_g3_group_state"),
        {"schema": "academic"},
    )
    academic_group_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    study_level_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    specialization_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    cohort_key: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)


class StudentTermEnrollment(G3Base):
    __tablename__ = "student_term_enrollments"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "student_id"], ["public.students.organization_id", "public.students.id"], name="fk_g3_ste_student", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "academic_term_id"], ["academic.academic_terms.organization_id", "academic.academic_terms.academic_term_id"], name="fk_g3_ste_term", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "academic_group_id"], ["academic.academic_groups.organization_id", "academic.academic_groups.academic_group_id"], name="fk_g3_ste_group", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "student_term_enrollment_id", "student_id", name="uq_g3_ste_org_id_student"),
        UniqueConstraint("organization_id", "student_term_enrollment_id", "student_id", "academic_term_id", "academic_group_id", name="uq_g3_ste_scope_tuple"),
        CheckConstraint("enrollment_state IN ('active', 'transferred', 'completed', 'cancelled')", name="ck_g3_ste_state"),
        CheckConstraint("effective_to IS NULL OR effective_to > effective_from", name="ck_g3_ste_effective_range"),
        Index("uq_g3_ste_current_student_term", "organization_id", "student_id", "academic_term_id", unique=True, postgresql_where=text("effective_to IS NULL AND enrollment_state = 'active'")),
        {"schema": "academic"},
    )
    student_term_enrollment_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    student_id: Mapped[int] = mapped_column(Integer, nullable=False)
    academic_term_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    academic_group_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    enrollment_state: Mapped[str] = mapped_column(String(16), nullable=False)
    effective_from: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[object | None] = mapped_column(DateTime(timezone=True))


class AcademicCourse(G3Base):
    __tablename__ = "courses"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id"], ["public.organizations.id"], name="fk_g3_course_org", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "course_id", name="uq_g3_course_org_id"),
        UniqueConstraint("organization_id", "course_code", name="uq_g3_course_code"),
        {"schema": "academic"},
    )
    course_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    course_code: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)


class CourseOffering(G3Base):
    __tablename__ = "course_offerings"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "course_id"], ["academic.courses.organization_id", "academic.courses.course_id"], name="fk_g3_offering_course", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "academic_term_id"], ["academic.academic_terms.organization_id", "academic.academic_terms.academic_term_id"], name="fk_g3_offering_term", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "study_level_id"], ["academic.study_levels.organization_id", "academic.study_levels.study_level_id"], name="fk_g3_offering_level", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "course_offering_id", name="uq_g3_offering_org_id"),
        UniqueConstraint("organization_id", "course_offering_id", "academic_term_id", name="uq_g3_offering_term_tuple"),
        UniqueConstraint("organization_id", "course_offering_id", "study_level_id", name="uq_g3_offering_level_tuple"),
        UniqueConstraint("organization_id", "academic_term_id", "offering_code", name="uq_g3_offering_code"),
        {"schema": "academic"},
    )
    course_offering_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    course_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    academic_term_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    study_level_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    offering_code: Mapped[str] = mapped_column(String(40), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)


class CourseOfferingGroup(G3Base):
    __tablename__ = "course_offering_groups"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "course_offering_id"], ["academic.course_offerings.organization_id", "academic.course_offerings.course_offering_id"], name="fk_g3_offering_group_offering", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "academic_group_id"], ["academic.academic_groups.organization_id", "academic.academic_groups.academic_group_id"], name="fk_g3_offering_group_group", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "course_offering_id", "academic_group_id", name="uq_g3_offering_group"),
        {"schema": "academic"},
    )
    organization_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_offering_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    academic_group_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)


class StudentCourseEnrollment(G3Base):
    __tablename__ = "student_course_enrollments"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "student_term_enrollment_id", "student_id", "academic_term_id", "academic_group_id"], ["academic.student_term_enrollments.organization_id", "academic.student_term_enrollments.student_term_enrollment_id", "academic.student_term_enrollments.student_id", "academic.student_term_enrollments.academic_term_id", "academic.student_term_enrollments.academic_group_id"], name="fk_g3_sce_exact_term_placement", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "course_offering_id", "academic_term_id"], ["academic.course_offerings.organization_id", "academic.course_offerings.course_offering_id", "academic.course_offerings.academic_term_id"], name="fk_g3_sce_offering_term", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "course_offering_id", "academic_group_id"], ["academic.course_offering_groups.organization_id", "academic.course_offering_groups.course_offering_id", "academic.course_offering_groups.academic_group_id"], name="fk_g3_sce_eligible_group", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "student_course_enrollment_id", name="uq_g3_sce_org_id"),
        CheckConstraint("enrollment_state IN ('active', 'withdrawn', 'completed')", name="ck_g3_sce_state"),
        CheckConstraint("(enrollment_state = 'withdrawn' AND withdrawn_at IS NOT NULL) OR (enrollment_state <> 'withdrawn' AND withdrawn_at IS NULL)", name="ck_g3_sce_withdrawal"),
        Index("uq_g3_sce_current_offering", "organization_id", "student_id", "course_offering_id", unique=True, postgresql_where=text("enrollment_state = 'active'")),
        {"schema": "academic"},
    )
    student_course_enrollment_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    student_term_enrollment_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    student_id: Mapped[int] = mapped_column(Integer, nullable=False)
    academic_term_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    academic_group_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    course_offering_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    enrollment_state: Mapped[str] = mapped_column(String(16), nullable=False)
    enrolled_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    withdrawn_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))


class StudentCourseAttempt(G3Base):
    __tablename__ = "student_course_attempts"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "student_course_enrollment_id"], ["academic.student_course_enrollments.organization_id", "academic.student_course_enrollments.student_course_enrollment_id"], name="fk_g3_attempt_enrollment", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "student_course_attempt_id", name="uq_g3_attempt_org_id"),
        UniqueConstraint("organization_id", "student_course_enrollment_id", "attempt_no", name="uq_g3_attempt_number"),
        CheckConstraint("attempt_no > 0", name="ck_g3_attempt_no"),
        CheckConstraint("attempt_state IN ('in_progress', 'completed', 'cancelled')", name="ck_g3_attempt_state"),
        {"schema": "academic"},
    )
    student_course_attempt_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    student_course_enrollment_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    attempt_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    attempt_state: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))


class CourseResult(G3Base):
    __tablename__ = "course_results"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "student_course_attempt_id"], ["academic.student_course_attempts.organization_id", "academic.student_course_attempts.student_course_attempt_id"], name="fk_g3_result_attempt", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "recorded_by_employee_id"], ["identity.employees.organization_id", "identity.employees.employee_id"], name="fk_g3_result_recorder", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "student_course_attempt_id", "course_result_id", name="uq_g3_result_scope"),
        UniqueConstraint("organization_id", "student_course_attempt_id", "result_version", name="uq_g3_result_version"),
        ForeignKeyConstraint(["organization_id", "student_course_attempt_id", "supersedes_result_id"], ["academic.course_results.organization_id", "academic.course_results.student_course_attempt_id", "academic.course_results.course_result_id"], name="fk_g3_result_supersedes_same_attempt", ondelete="RESTRICT"),
        CheckConstraint("result_version > 0", name="ck_g3_result_version"),
        CheckConstraint("score >= 0 AND maximum_score > 0 AND score <= maximum_score", name="ck_g3_result_score_bounds"),
        CheckConstraint("outcome IN ('pass', 'fail', 'incomplete', 'withdrawn')", name="ck_g3_result_outcome"),
        {"schema": "academic"},
    )
    course_result_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    student_course_attempt_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    result_version: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    score: Mapped[object] = mapped_column(Numeric(8, 2), nullable=False)
    maximum_score: Mapped[object] = mapped_column(Numeric(8, 2), nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    recorded_by_employee_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    recorded_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    supersedes_result_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True))


class AcademicYearFreeze(G3Base):
    __tablename__ = "academic_year_freezes"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "student_id"], ["public.students.organization_id", "public.students.id"], name="fk_g3_freeze_student", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "academic_year_id"], ["academic.academic_years.organization_id", "academic.academic_years.academic_year_id"], name="fk_g3_freeze_year", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "academic_year_freeze_id", "student_id", "academic_year_id", name="uq_g3_freeze_scope"),
        CheckConstraint("freeze_state IN ('submitted', 'approved', 'resolution_required', 'resumed', 'rejected')", name="ck_g3_freeze_state"),
        CheckConstraint("(freeze_state = 'resumed' AND resumed_at IS NOT NULL) OR (freeze_state <> 'resumed' AND resumed_at IS NULL)", name="ck_g3_freeze_resumed_at"),
        Index("uq_g3_freeze_active", "organization_id", "student_id", "academic_year_id", unique=True, postgresql_where=text("freeze_state IN ('submitted', 'approved', 'resolution_required')")),
        {"schema": "academic"},
    )
    academic_year_freeze_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    student_id: Mapped[int] = mapped_column(Integer, nullable=False)
    academic_year_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    submitted_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    freeze_state: Mapped[str] = mapped_column(String(20), nullable=False)
    resumed_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))
    resolution_reason: Mapped[str | None] = mapped_column(Text)


class FreezeTermContext(G3Base):
    __tablename__ = "freeze_term_contexts"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "academic_year_freeze_id", "student_id", "academic_year_id"], ["academic.academic_year_freezes.organization_id", "academic.academic_year_freezes.academic_year_freeze_id", "academic.academic_year_freezes.student_id", "academic.academic_year_freezes.academic_year_id"], name="fk_g3_freeze_term_freeze", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "student_term_enrollment_id", "student_id", "academic_term_id", "academic_group_id"], ["academic.student_term_enrollments.organization_id", "academic.student_term_enrollments.student_term_enrollment_id", "academic.student_term_enrollments.student_id", "academic.student_term_enrollments.academic_term_id", "academic.student_term_enrollments.academic_group_id"], name="fk_g3_freeze_term_exact_placement", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "academic_year_freeze_id", "student_term_enrollment_id", name="uq_g3_freeze_term_once"),
        {"schema": "academic"},
    )
    freeze_term_context_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    academic_year_freeze_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    student_id: Mapped[int] = mapped_column(Integer, nullable=False)
    academic_year_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    student_term_enrollment_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    academic_group_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    academic_term_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    captured_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class AcademicRoom(G3Base):
    __tablename__ = "rooms"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "branch_id"], ["public.branches.organization_id", "public.branches.id"], name="fk_g3_room_branch_org", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "branch_id", "room_code", name="uq_g3_room_branch_code"),
        UniqueConstraint("organization_id", "room_id", name="uq_g3_room_org_id"),
        CheckConstraint("capacity > 0", name="ck_g3_room_capacity"),
        CheckConstraint("room_state IN ('active', 'inactive', 'maintenance')", name="ck_g3_room_state"),
        {"schema": "academic"},
    )
    room_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    branch_id: Mapped[int] = mapped_column(Integer, nullable=False)
    room_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    room_state: Mapped[str] = mapped_column(String(16), nullable=False)


class LectureSession(G3Base):
    __tablename__ = "lecture_sessions"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "study_level_id"], ["academic.study_levels.organization_id", "academic.study_levels.study_level_id"], name="fk_g3_lecture_study_level", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "responsible_employee_id"], ["identity.employees.organization_id", "identity.employees.employee_id"], name="fk_g3_lecture_employee", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "room_id"], ["academic.rooms.organization_id", "academic.rooms.room_id"], name="fk_g3_lecture_room", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "lecture_session_id", name="uq_g3_lecture_org_id"),
        UniqueConstraint("organization_id", "lecture_session_id", "study_level_id", name="uq_g3_lecture_level_tuple"),
        UniqueConstraint("organization_id", "lecture_session_id", "study_level_id", "scheduled_start_at", "scheduled_end_at", name="uq_g3_lecture_scope_time"),
        CheckConstraint("scheduled_start_at < scheduled_end_at", name="ck_g3_lecture_time"),
        CheckConstraint("session_state IN ('scheduled', 'open', 'completed', 'cancelled')", name="ck_g3_lecture_state"),
        ExcludeConstraint(
            ("organization_id", "="), ("room_id", "="),
            (text("tstzrange(scheduled_start_at, scheduled_end_at, '[)')"), "&&"),
            using="gist", where=text("session_state <> 'cancelled'"),
            name="ex_g3_lecture_room_no_overlap",
        ),
        ExcludeConstraint(
            ("organization_id", "="), ("responsible_employee_id", "="),
            (text("tstzrange(scheduled_start_at, scheduled_end_at, '[)')"), "&&"),
            using="gist", where=text("session_state <> 'cancelled'"),
            name="ex_g3_lecture_employee_no_overlap",
        ),
        {"schema": "academic"},
    )
    lecture_session_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    study_level_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    responsible_employee_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    room_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    scheduled_start_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_end_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    session_state: Mapped[str] = mapped_column(String(16), nullable=False)


class LectureSessionOffering(G3Base):
    __tablename__ = "lecture_session_offerings"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "lecture_session_id", "study_level_id"], ["academic.lecture_sessions.organization_id", "academic.lecture_sessions.lecture_session_id", "academic.lecture_sessions.study_level_id"], name="fk_g3_session_offering_session", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "course_offering_id", "study_level_id"], ["academic.course_offerings.organization_id", "academic.course_offerings.course_offering_id", "academic.course_offerings.study_level_id"], name="fk_g3_session_offering_level", ondelete="RESTRICT"),
        {"schema": "academic"},
    )
    organization_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lecture_session_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    course_offering_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    study_level_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)


class LectureSessionGroup(G3Base):
    __tablename__ = "lecture_session_groups"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "lecture_session_id", "study_level_id", "scheduled_start_at", "scheduled_end_at"], ["academic.lecture_sessions.organization_id", "academic.lecture_sessions.lecture_session_id", "academic.lecture_sessions.study_level_id", "academic.lecture_sessions.scheduled_start_at", "academic.lecture_sessions.scheduled_end_at"], name="fk_g3_session_group_session", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "academic_group_id", "study_level_id"], ["academic.academic_groups.organization_id", "academic.academic_groups.academic_group_id", "academic.academic_groups.study_level_id"], name="fk_g3_session_group_level", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "lecture_session_id", "academic_group_id", name="uq_g3_session_group"),
        ExcludeConstraint(
            ("organization_id", "="), ("academic_group_id", "="),
            (text("tstzrange(scheduled_start_at, scheduled_end_at, '[)')"), "&&"),
            using="gist", name="ex_g3_group_no_overlap",
        ),
        {"schema": "academic"},
    )
    organization_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lecture_session_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    academic_group_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    study_level_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    scheduled_start_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_end_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)


class LectureAttendance(G3Base):
    __tablename__ = "lecture_attendance"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "lecture_session_id"], ["academic.lecture_sessions.organization_id", "academic.lecture_sessions.lecture_session_id"], name="fk_g3_attendance_session", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "student_id"], ["public.students.organization_id", "public.students.id"], name="fk_g3_attendance_student", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "lecture_session_id", "student_id", name="uq_g3_attendance_student_session"),
        CheckConstraint("attendance_state IN ('present', 'late', 'absent', 'excused', 'manual')", name="ck_g3_attendance_state"),
        {"schema": "academic"},
    )
    lecture_attendance_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False)
    lecture_session_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    student_id: Mapped[int] = mapped_column(Integer, nullable=False)
    attendance_state: Mapped[str] = mapped_column(String(16), nullable=False)
    marked_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    attendance_source: Mapped[str] = mapped_column(String(20), nullable=False)
