from __future__ import annotations
from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base
from .base import TimestampMixin

class Employee(TimestampMixin, Base):
    """Institutional employee record, deliberately separate from login accounts."""
    __tablename__ = "employees"
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_employees_org_branch_id"),
        UniqueConstraint("organization_id", "branch_id", "employee_code", name="uq_employees_branch_code"),
        ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], ondelete="RESTRICT", name="fk_employees_branch_scope"),
        CheckConstraint("status IN ('active', 'inactive')", name="ck_employees_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(nullable=False, index=True)
    employee_code: Mapped[str] = mapped_column(String(64), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))
