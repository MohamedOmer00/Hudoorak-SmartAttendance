
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


class FaceEmbedding(Base):
    """
    Face Embedding Model
    نموذج تخزين البصمات الرقمية للوجوه.
    """

    __tablename__ = "face_embeddings"

    __table_args__ = (
        CheckConstraint(
            "embedding_dimension > 0",
            name="ck_face_embeddings_dimension",
        ),
        Index(
            "ix_face_embeddings_student_active",
            "student_id",
            "is_active",
        ),
    )

    # Primary Key - المفتاح الأساسي
    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    # Student ID - صاحب البصمة
    student_id: Mapped[int] = mapped_column(
        ForeignKey(
            "students.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    # Consent ID - الموافقة المرتبطة بالبصمة
    consent_id: Mapped[int] = mapped_column(
        ForeignKey(
            "biometric_consents.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    # Model Name - اسم نموذج التعرف
    model_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    # Model Version - إصدار النموذج
    model_version: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
    )

    # Embedding Data - بيانات البصمة الرقمية
    embedding_data: Mapped[bytes] = mapped_column(
        LargeBinary,
        nullable=False,
    )

    # Embedding Dimension - أبعاد البصمة
    embedding_dimension: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # Embedding Data Type - نوع البيانات
    embedding_dtype: Mapped[str] = mapped_column(
        String(20),
        default="float32",
        server_default=text("'float32'"),
        nullable=False,
    )

    # Normalization Status - هل البصمة موحدة؟
    is_normalized: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=true(),
        nullable=False,
    )

    # Active Status - هل البصمة نشطة؟
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=true(),
        nullable=False,
    )

    # Created At - تاريخ إنشاء البصمة
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Student Relationship - العلاقة مع الطالب
    student: Mapped["Student"] = relationship(
        back_populates="face_embeddings",
    )

    # Consent Relationship - العلاقة مع الموافقة
    consent: Mapped["BiometricConsent"] = relationship(
        back_populates="face_embeddings",
    )
