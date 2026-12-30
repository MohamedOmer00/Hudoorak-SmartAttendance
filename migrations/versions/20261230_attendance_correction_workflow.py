"""Add student attendance correction requests, reviewer permission, and audit events."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261230_attendance_correction_workflow"
down_revision: Union[str, Sequence[str], None] = "20261230_faculty_manual_attendance"
branch_labels = None
depends_on = None


PERMISSIONS = (
    {
        "code": "student.attendance.corrections.request",
        "name": "Request correction of own lecture attendance",
        "description": "Allows students to request a review of their own completed lecture attendance records.",
    },
    {
        "code": "academic.attendance.corrections.review",
        "name": "Review lecture attendance corrections",
        "description": "Allows authorized branch administrators to approve or reject student lecture attendance correction requests.",
    },
)


def upgrade() -> None:
    bind = op.get_bind()
    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Integer()),
        sa.column("code", sa.String(length=120)),
        sa.column("name", sa.String(length=150)),
        sa.column("description", sa.Text()),
    )
    roles = sa.table(
        "roles",
        sa.column("id", sa.Integer()),
        sa.column("organization_id", sa.Integer()),
        sa.column("code", sa.String(length=80)),
        sa.column("is_system", sa.Boolean()),
        sa.column("is_active", sa.Boolean()),
    )
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Integer()),
        sa.column("permission_id", sa.Integer()),
    )

    permission_ids: dict[str, int] = {}
    for item in PERMISSIONS:
        permission_id = bind.execute(
            sa.select(permissions.c.id).where(permissions.c.code == item["code"])
        ).scalar_one_or_none()
        if permission_id is None:
            bind.execute(permissions.insert().values(**item))
            permission_id = bind.execute(
                sa.select(permissions.c.id).where(permissions.c.code == item["code"])
            ).scalar_one()
        permission_ids[item["code"]] = int(permission_id)

    student_role = bind.execute(
        sa.select(roles.c.id, roles.c.is_system, roles.c.is_active).where(
            roles.c.code == "student",
            roles.c.organization_id.is_(None),
        )
    ).first()
    if student_role is None or not student_role.is_system or not student_role.is_active:
        raise RuntimeError(
            "The active global student system role must exist before attendance correction requests are enabled."
        )

    student_permission_id = permission_ids["student.attendance.corrections.request"]
    linked = bind.execute(
        sa.select(role_permissions.c.role_id).where(
            role_permissions.c.role_id == student_role.id,
            role_permissions.c.permission_id == student_permission_id,
        )
    ).first()
    if linked is None:
        bind.execute(role_permissions.insert().values(
            role_id=student_role.id,
            permission_id=student_permission_id,
        ))

    bootstrap_role_ids = bind.execute(
        sa.select(roles.c.id).where(
            roles.c.code == "bootstrap_branch_admin",
            roles.c.organization_id.is_not(None),
            roles.c.is_system.is_(False),
        )
    ).scalars().all()
    reviewer_permission_id = permission_ids["academic.attendance.corrections.review"]
    for role_id in bootstrap_role_ids:
        already_linked = bind.execute(
            sa.select(role_permissions.c.role_id).where(
                role_permissions.c.role_id == role_id,
                role_permissions.c.permission_id == reviewer_permission_id,
            )
        ).first()
        if already_linked is None:
            bind.execute(role_permissions.insert().values(
                role_id=role_id,
                permission_id=reviewer_permission_id,
            ))

    op.create_table(
        "lecture_attendance_correction_requests",
        sa.Column("request_id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("academic_term_id", sa.Integer(), nullable=False),
        sa.Column("lecture_session_id", sa.Integer(), nullable=False),
        sa.Column("student_term_enrollment_id", sa.Integer(), nullable=False),
        sa.Column("original_attendance_id", sa.Integer(), nullable=True),
        sa.Column("previous_status", sa.String(length=20), nullable=False),
        sa.Column("requested_status", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("requested_by", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("reviewed_by", sa.String(length=128), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_reason", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "previous_status IN ('present', 'late', 'excused', 'absent')",
            name="ck_lecture_attendance_correction_previous_status",
        ),
        sa.CheckConstraint(
            "requested_status IN ('present', 'late', 'excused')",
            name="ck_lecture_attendance_correction_requested_status",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_lecture_attendance_correction_status",
        ),
        sa.CheckConstraint(
            "length(reason) BETWEEN 3 AND 500",
            name="ck_lecture_attendance_correction_reason",
        ),
        sa.CheckConstraint(
            "review_reason IS NULL OR length(review_reason) <= 500",
            name="ck_lecture_attendance_correction_review_reason",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_lecture_attendance_correction_branch_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id", "academic_term_id", "lecture_session_id"],
            [
                "lecture_sessions.organization_id",
                "lecture_sessions.branch_id",
                "lecture_sessions.academic_term_id",
                "lecture_sessions.id",
            ],
            name="fk_lecture_attendance_correction_session_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            [
                "organization_id",
                "branch_id",
                "academic_term_id",
                "student_term_enrollment_id",
            ],
            [
                "student_term_enrollments.organization_id",
                "student_term_enrollments.branch_id",
                "student_term_enrollments.academic_term_id",
                "student_term_enrollments.id",
            ],
            name="fk_lecture_attendance_correction_enrollment_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["original_attendance_id"],
            ["lecture_attendance.id"],
            name="fk_lecture_attendance_correction_original_attendance",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_lecture_attendance_correction_organization",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "branch_id",
            "request_id",
            name="uq_lecture_attendance_correction_scope_id",
        ),
    )
    op.create_index(
        "uq_lecture_attendance_correction_pending",
        "lecture_attendance_correction_requests",
        [
            "organization_id",
            "branch_id",
            "lecture_session_id",
            "student_term_enrollment_id",
        ],
        unique=True,
        sqlite_where=sa.text("status = 'pending'"),
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        "ix_lecture_attendance_correction_status_created",
        "lecture_attendance_correction_requests",
        ["organization_id", "branch_id", "status", "created_at"],
        unique=False,
    )

    op.create_table(
        "lecture_attendance_correction_events",
        sa.Column("event_id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("actor_type", sa.String(length=20), nullable=False),
        sa.Column("actor_id", sa.String(length=128), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("attendance_status_before", sa.String(length=20), nullable=False),
        sa.Column("attendance_status_after", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "actor_type IN ('student', 'admin')",
            name="ck_lecture_attendance_correction_event_actor",
        ),
        sa.CheckConstraint(
            "action IN ('requested', 'approved', 'rejected')",
            name="ck_lecture_attendance_correction_event_action",
        ),
        sa.CheckConstraint(
            "attendance_status_before IN ('present', 'late', 'excused', 'absent')",
            name="ck_lecture_attendance_correction_event_before",
        ),
        sa.CheckConstraint(
            "attendance_status_after IN ('present', 'late', 'excused', 'absent')",
            name="ck_lecture_attendance_correction_event_after",
        ),
        sa.CheckConstraint(
            "length(reason) BETWEEN 3 AND 500",
            name="ck_lecture_attendance_correction_event_reason",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id", "request_id"],
            [
                "lecture_attendance_correction_requests.organization_id",
                "lecture_attendance_correction_requests.branch_id",
                "lecture_attendance_correction_requests.request_id",
            ],
            name="fk_lecture_attendance_correction_event_request_scope",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_lecture_attendance_correction_event_request_time",
        "lecture_attendance_correction_events",
        ["organization_id", "branch_id", "request_id", "occurred_at"],
        unique=False,
    )


def downgrade() -> None:
    bind = op.get_bind()
    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Integer()),
        sa.column("code", sa.String(length=120)),
    )
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Integer()),
        sa.column("permission_id", sa.Integer()),
    )
    permission_ids = bind.execute(
        sa.select(permissions.c.id).where(
            permissions.c.code.in_([item["code"] for item in PERMISSIONS])
        )
    ).scalars().all()
    if permission_ids:
        bind.execute(
            role_permissions.delete().where(
                role_permissions.c.permission_id.in_(permission_ids)
            )
        )

    op.drop_index(
        "ix_lecture_attendance_correction_event_request_time",
        table_name="lecture_attendance_correction_events",
    )
    op.drop_table("lecture_attendance_correction_events")
    op.drop_index(
        "ix_lecture_attendance_correction_status_created",
        table_name="lecture_attendance_correction_requests",
    )
    op.drop_index(
        "uq_lecture_attendance_correction_pending",
        table_name="lecture_attendance_correction_requests",
    )
    op.drop_table("lecture_attendance_correction_requests")

    bind.execute(
        permissions.delete().where(
            permissions.c.code.in_([item["code"] for item in PERMISSIONS])
        )
    )
