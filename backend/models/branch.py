
from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    String,
    UniqueConstraint,
    text
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base
from .base import TimestampMixin


class Branch(TimestampMixin, Base):

    __tablename__ = "branches"

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "code",
            name="uq_branches_org_code"
        ),
        UniqueConstraint(
            "organization_id",
            "id",
            name="uq_branches_org_id_id",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive', 'suspended')",
            name="ck_branches_status"
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True
    )

    organization_id: Mapped[int] = mapped_column(
        ForeignKey(
            "organizations.id",
            ondelete="RESTRICT"
        ),
        nullable=False,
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

    organization: Mapped["Organization"] = relationship(
        back_populates="branches"
    )

    students: Mapped[list["Student"]] = relationship(
        back_populates="branch"
    )
