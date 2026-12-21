"""Add branch-scoped employees and rooms; bind lecture schedule and attendance audit.
Revision ID: 20261221_hud03d_schedule
Revises: 20261221_hud03c_courses
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
revision: str = "20261221_hud03d_schedule"
down_revision: Union[str, Sequence[str], None] = "20261221_hud03c_courses"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("employees",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("employee_code", sa.String(64), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("email", sa.String(254), nullable=True),
        sa.Column("phone", sa.String(30), nullable=True),
        sa.Column("status", sa.String(20), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], ondelete="RESTRICT", name="fk_employees_branch_scope"),
        sa.UniqueConstraint("organization_id", "branch_id", "id", name="uq_employees_org_branch_id"),
        sa.UniqueConstraint("organization_id", "branch_id", "employee_code", name="uq_employees_branch_code"),
        sa.CheckConstraint("status IN ('active', 'inactive')", name="ck_employees_status"))
    op.create_index("ix_employees_organization_id", "employees", ["organization_id"])
    op.create_index("ix_employees_branch_id", "employees", ["branch_id"])
    op.create_table("rooms",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(20), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], ondelete="RESTRICT", name="fk_rooms_branch_scope"),
        sa.UniqueConstraint("organization_id", "branch_id", "id", name="uq_rooms_org_branch_id"),
        sa.UniqueConstraint("organization_id", "branch_id", "code", name="uq_rooms_branch_code"),
        sa.CheckConstraint("status IN ('active', 'inactive')", name="ck_rooms_status"),
        sa.CheckConstraint("capacity IS NULL OR capacity > 0", name="ck_rooms_capacity_positive"))
    op.create_index("ix_rooms_organization_id", "rooms", ["organization_id"])
    op.create_index("ix_rooms_branch_id", "rooms", ["branch_id"])
    with op.batch_alter_table("lecture_sessions") as batch:
        batch.add_column(sa.Column("instructor_employee_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("room_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_lecture_sessions_instructor_scope", "employees",
            ["organization_id", "branch_id", "instructor_employee_id"], ["organization_id", "branch_id", "id"], ondelete="RESTRICT")
        batch.create_foreign_key("fk_lecture_sessions_room_scope", "rooms",
            ["organization_id", "branch_id", "room_id"], ["organization_id", "branch_id", "id"], ondelete="RESTRICT")
        batch.create_index("ix_lecture_sessions_instructor_employee_id", ["instructor_employee_id"])
        batch.create_index("ix_lecture_sessions_room_id", ["room_id"])
    with op.batch_alter_table("lecture_attendance") as batch:
        batch.add_column(sa.Column("recorded_by", sa.String(64), nullable=True))
        batch.add_column(sa.Column("reason", sa.String(500), nullable=True))

def downgrade() -> None:
    with op.batch_alter_table("lecture_attendance") as batch:
        batch.drop_column("reason")
        batch.drop_column("recorded_by")
    with op.batch_alter_table("lecture_sessions") as batch:
        batch.drop_index("ix_lecture_sessions_room_id")
        batch.drop_index("ix_lecture_sessions_instructor_employee_id")
        batch.drop_constraint("fk_lecture_sessions_room_scope", type_="foreignkey")
        batch.drop_constraint("fk_lecture_sessions_instructor_scope", type_="foreignkey")
        batch.drop_column("room_id")
        batch.drop_column("instructor_employee_id")
    op.drop_index("ix_rooms_branch_id", table_name="rooms")
    op.drop_index("ix_rooms_organization_id", table_name="rooms")
    op.drop_table("rooms")
    op.drop_index("ix_employees_branch_id", table_name="employees")
    op.drop_index("ix_employees_organization_id", table_name="employees")
    op.drop_table("employees")
