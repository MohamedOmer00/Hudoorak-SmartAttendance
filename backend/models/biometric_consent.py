from datetime import datetime

from sqlalchemy import (
    Boolean,
    false,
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
    نموذج تسجيل موافقات استخدام البيانات البيومترية.
    """

    __tablename__ = "biometric_consents"

    __table_args__ = (
        CheckConstraint(
            "action IN ('granted', 'withdrawn', 'expired')",
            name="ck_biometric_consents_action",
        ),
        Index(
            "ix_biometric_consents_student_purpose_recorded",
            "student_id",
            "purpose",
            "recorded_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False,
    )

    purpose: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    action: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    policy_version: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )

    source: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    # Evidence that the student personally confirmed biometric consent.
    student_confirmed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )

    confirmation_method: Mapped[str | None] = mapped_column(
        String(40), nullable=True
    )

    witnessed_by: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    evidence_reference: Mapped[str | None] = mapped_column(
        String(160), nullable=True
    )

    student_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    student: Mapped["Student"] = relationship(
        back_populates="biometric_consents",
    )

    face_embeddings: Mapped[list["FaceEmbedding"]] = relationship(
        back_populates="consent",
        passive_deletes="all",
    )
