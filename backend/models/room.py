from __future__ import annotations
from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base
from .base import TimestampMixin

class Room(TimestampMixin, Base):
    """A physical teaching room scoped to one institution branch."""
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_rooms_org_branch_id"),
        UniqueConstraint("organization_id", "branch_id", "code", name="uq_rooms_branch_code"),
        ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], ondelete="RESTRICT", name="fk_rooms_branch_scope"),
        CheckConstraint("status IN ('active', 'inactive')", name="ck_rooms_status"),
        CheckConstraint("capacity IS NULL OR capacity > 0", name="ck_rooms_capacity_positive"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))
