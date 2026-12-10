
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


class BiometricConsent(Base):
    """
    Biometric Consent Model
    نموذج توثيق موافقات استخدام البيانات البيومترية.
    """

    __tablename__ = "biometric_consents"

    __table_args__ = (
        CheckConstraint(
            "action IN ('granted', 'withdrawn', 'expired')",
            name="ck_biometric_consents_action",
        ),
        Index(
            "ix_biometric_consents_student_purpose_date",
            "student_id",
            "purpose",
            "recorded_at",
        ),
    )

    # Primary Key - المفتاح الأساسي
    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    # Student ID - الطالب صاحب الموافقة
    student_id: Mapped[int] = mapped_column(
        ForeignKey(
            "students.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    # Purpose - الغرض من استخدام البيانات
    purpose: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
    )

    # Action - منح أو سحب أو انتهاء الموافقة
    action: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    # Policy Version - إصدار سياسة الخصوصية
    policy_version: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )

    # Source - مصدر تسجيل الموافقة
    source: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    # Recorded At - وقت تسجيل الحدث
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Student Relationship - العلاقة مع الطالب
    student: Mapped["Student"] = relationship(
        back_populates="biometric_consents",
    )

    # Face Embeddings Relationship - البصمات المرتبطة بالموافقة
    face_embeddings: Mapped[list["FaceEmbedding"]] = relationship(
        back_populates="consent",
        passive_deletes="all",
    )
