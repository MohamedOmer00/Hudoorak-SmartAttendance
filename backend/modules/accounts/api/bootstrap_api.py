from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.models.branch import Branch
from backend.models.membership_role import MembershipRole
from backend.models.organization import Organization
from backend.models.permission import Permission
from backend.models.role import Role
from backend.models.role_permission import RolePermission
from backend.models.user import User
from backend.modules.accounts.application.account_service import (
    AccountConflictError,
    AccountValidationError,
    create_account,
)
from backend.modules.local_admin import require_local_admin
from backend.modules.memberships.application.membership_service import (
    create_membership,
)


router = APIRouter(
    prefix="/api/local-admin/identity",
    tags=["Local identity bootstrap"],
)

INITIAL_ADMIN_PERMISSIONS = (
    "attendance.points.manage",
    "attendance.devices.manage",
    "retention.holds.manage",
    "attendance.gate.correct",
    "attendance.gate.manual",
    "roles.assign",
    "identity.users.manage",
    "identity.memberships.manage",
    "academic.structure.manage",
    "academic.students.manage",
    "academic.enrollments.manage",
    "academic.courses.manage",
    "academic.schedule.manage",
    "academic.lecture_attendance.manual",
    "academic.attendance.corrections.review",
)


class InitialAdminInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: int = Field(gt=0)
    branch_id: int = Field(gt=0)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=20)
    password: str = Field(min_length=12, max_length=1024)


@router.post("/bootstrap", status_code=status.HTTP_201_CREATED)
def bootstrap_first_administrator(
    payload: InitialAdminInput,
    _: str = Depends(require_local_admin),
):
    """
    One-time local bootstrap. It is available only while the users table is
    empty and only through the existing loopback-only local administrator.
    """
    try:
        with SessionLocal.begin() as db:
            existing_users = db.scalar(
                select(func.count()).select_from(User)
            ) or 0
            if existing_users:
                raise HTTPException(
                    status_code=409,
                    detail="Identity bootstrap is closed because an account already exists.",
                )

            organization = db.scalar(
                select(Organization).where(
                    Organization.id == payload.organization_id,
                    Organization.status == "active",
                )
            )
            branch = db.scalar(
                select(Branch).where(
                    Branch.id == payload.branch_id,
                    Branch.organization_id == payload.organization_id,
                    Branch.status == "active",
                )
            )
            if organization is None or branch is None:
                raise HTTPException(
                    status_code=422,
                    detail="Choose an active branch belonging to the selected organization.",
                )

            permission_rows = db.scalars(
                select(Permission).where(
                    Permission.code.in_(INITIAL_ADMIN_PERMISSIONS)
                )
            ).all()
            found_codes = {item.code for item in permission_rows}
            if found_codes != set(INITIAL_ADMIN_PERMISSIONS):
                raise HTTPException(
                    status_code=503,
                    detail="The authorization permissions are not fully installed. Apply the approved database migration first.",
                )

            user = create_account(
                db,
                password=payload.password,
                email=payload.email,
                phone=payload.phone,
            )
            membership = create_membership(
                db,
                user_id=user.id,
                organization_id=organization.id,
                status="active",
            )

            role = Role(
                organization_id=organization.id,
                code="bootstrap_branch_admin",
                name="مدير الفرع الأول",
                description="Initial branch administrator provisioned on this local installation.",
                is_system=False,
                is_active=True,
            )
            db.add(role)
            db.flush()

            db.add_all([
                RolePermission(
                    role_id=role.id,
                    permission_id=permission.id,
                )
                for permission in permission_rows
            ])

            assignment = MembershipRole(
                membership_id=membership.id,
                organization_id=organization.id,
                role_id=role.id,
                branch_id=branch.id,
                granted_by=user.id,
            )
            db.add(assignment)
            db.flush()

            result = {
                "created": True,
                "user_id": user.id,
                "membership_id": membership.id,
                "role_id": role.id,
                "role_code": role.code,
                "organization_id": organization.id,
                "branch_id": branch.id,
                "next_step": "Sign in through /identity/ using the new email or phone and password.",
            }

        return result

    except AccountConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AccountValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail="The initial account conflicts with existing identity data.",
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Identity bootstrap storage is unavailable.",
        ) from exc
