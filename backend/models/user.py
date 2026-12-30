from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base
from .base import TimestampMixin


class User(TimestampMixin, Base):
    """
    User Account Model
    نموذج حساب المستخدم المستقل عن سجلات الطلاب والموظفين.
    """

    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "email IS NOT NULL OR phone IS NOT NULL",
            name="ck_users_email_or_phone_required",
        ),
        Index(
            "uq_users_email",
            "email",
            unique=True,
        ),
        Index(
            "uq_users_phone",
            "phone",
            unique=True,
        ),
        Index(
            "ix_users_active",
            "is_active",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    email: Mapped[str | None] = mapped_column(
        String(254),
        nullable=True,
    )

    phone: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("true"),
        nullable=False,
    )

    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    phone_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # A login identity may be linked to academic and/or employee profiles.
    student_profiles: Mapped[list["Student"]] = relationship(
        "Student",
        back_populates="user",
    )

    employee_profiles: Mapped[list["Employee"]] = relationship(
        "Employee",
        back_populates="user",
    )
