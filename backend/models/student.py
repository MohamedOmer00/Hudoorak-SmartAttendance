
from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base
from .base import TimestampMixin


class Student(TimestampMixin, Base):
    """
    Student Model
    نموذج بيانات الطلاب.
    """

    __tablename__ = "students"

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "student_code",
            name="uq_students_org_code",
        ),
        UniqueConstraint(
            "organization_id",
            "branch_id",
            "id",
            name="uq_students_org_branch_id_id",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive', 'graduated', 'suspended')",
            name="ck_students_status",
        ),
        Index(
            "ix_students_org_status",
            "organization_id",
            "status",
        ),
    )

    # Primary Key - المفتاح الأساسي
    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True,
    )

    # Organization ID - المؤسسة
    organization_id: Mapped[int] = mapped_column(
        ForeignKey(
            "organizations.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    # Branch ID - الفرع
    branch_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "branches.id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    # Student Code - الرقم التعريفي للطالب
    student_code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    # Full Name - الاسم الكامل
    full_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    # Status - حالة الطالب
    status: Mapped[str] = mapped_column(
        String(20),
        default="active",
        server_default=text("'active'"),
        nullable=False,
    )

    # Organization Relationship
    organization: Mapped["Organization"] = relationship(
        back_populates="students",
    )

    # Branch Relationship
    branch: Mapped["Branch | None"] = relationship(
        back_populates="students",
    )

    # Biometric Consent Relationship
    biometric_consents: Mapped[list["BiometricConsent"]] = relationship(
        back_populates="student",
        passive_deletes="all",
    )

    # Face Embeddings Relationship
    face_embeddings: Mapped[list["FaceEmbedding"]] = relationship(
        back_populates="student",
        passive_deletes="all",
    )
