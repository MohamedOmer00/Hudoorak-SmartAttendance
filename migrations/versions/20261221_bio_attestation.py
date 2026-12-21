"""add witnessed biometric consent evidence fields"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261221_bio_attestation"
down_revision: Union[str, Sequence[str], None] = "20261219_sqlite_gate"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("biometric_consents", schema=None) as batch_op:
        batch_op.add_column(sa.Column("student_confirmed", sa.Boolean(), server_default=sa.false(), nullable=False))
        batch_op.add_column(sa.Column("confirmation_method", sa.String(length=40), nullable=True))
        batch_op.add_column(sa.Column("witnessed_by", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("evidence_reference", sa.String(length=160), nullable=True))
        batch_op.add_column(sa.Column("student_confirmed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("biometric_consents", schema=None) as batch_op:
        batch_op.drop_column("student_confirmed_at")
        batch_op.drop_column("evidence_reference")
        batch_op.drop_column("witnessed_by")
        batch_op.drop_column("confirmation_method")
        batch_op.drop_column("student_confirmed")
