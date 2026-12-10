
from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    String,
    UniqueConstraint,
    text
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base
from .base import TimestampMixin


class Organization(TimestampMixin, Base):

    __tablename__ = "organizations"

    __table_args__ = (
        UniqueConstraint(
            "code",
            name="uq_organizations_code"
        ),
        CheckConstraint(
            "status IN ('active', 'inactive', 'suspended')",
            name="ck_organizations_status"
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True
    )

    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False
    )

    code: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="active",
        server_default=text("'active'"),
        nullable=False
    )

    branches: Mapped[list["Branch"]] = relationship(
        back_populates="organization"
    )

    students: Mapped[list["Student"]] = relationship(
        back_populates="organization"
    )
