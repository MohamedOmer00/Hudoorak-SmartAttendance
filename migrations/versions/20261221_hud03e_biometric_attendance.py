"""Persist provenance for biometric lecture attendance.
Revision ID: 20261221_hud03e_biometric_attendance
Revises: 20261221_hud03d_schedule
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261221_hud03e_biometric_attendance"
down_revision: Union[str, Sequence[str], None] = "20261221_hud03d_schedule"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("lecture_attendance") as batch:
        batch.add_column(sa.Column("biometric_consent_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("face_embedding_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("capture_device_id", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("pad_decision", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("pad_provider", sa.String(length=100), nullable=True))
        batch.add_column(sa.Column("pad_model_version", sa.String(length=120), nullable=True))
        batch.add_column(sa.Column("recognition_provider", sa.String(length=100), nullable=True))
        batch.add_column(sa.Column("recognition_model_version", sa.String(length=120), nullable=True))
        batch.add_column(sa.Column("face_similarity", sa.Float(), nullable=True))
        batch.create_foreign_key(
            "fk_lecture_attendance_biometric_consent",
            "biometric_consents",
            ["biometric_consent_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch.create_index(
            "ix_lecture_attendance_capture_device",
            ["organization_id", "branch_id", "capture_device_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("lecture_attendance") as batch:
        batch.drop_index("ix_lecture_attendance_capture_device")
        batch.drop_constraint(
            "fk_lecture_attendance_biometric_consent",
            type_="foreignkey",
        )
        batch.drop_column("face_similarity")
        batch.drop_column("recognition_model_version")
        batch.drop_column("recognition_provider")
        batch.drop_column("pad_model_version")
        batch.drop_column("pad_provider")
        batch.drop_column("pad_decision")
        batch.drop_column("capture_device_id")
        batch.drop_column("face_embedding_id")
        batch.drop_column("biometric_consent_id")
