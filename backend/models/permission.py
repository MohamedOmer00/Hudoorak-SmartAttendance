from __future__ import annotations

from sqlalchemy import String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base
from .base import TimestampMixin


class Permission(TimestampMixin, Base):
    """A centrally defined atomic system permission."""

    __tablename__ = "permissions"

    __table_args__ = (
        UniqueConstraint(
            "code",
            name="uq_permissions_code",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    code: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
