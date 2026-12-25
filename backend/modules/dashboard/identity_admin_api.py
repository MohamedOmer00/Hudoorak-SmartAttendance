from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.models.membership import Membership
from backend.models.permission import Permission
from backend.models.role import Role
from backend.models.role_permission import RolePermission
from backend.models.user import User
from backend.modules.accounts.application.account_service import (
    AccountConflictError,
    AccountValidationError,
    create_account,
)
from backend.modules.accounts.application.session_service import revoke_all_sessions
from backend.modules.attendance.api import AttendanceAdminPrincipal, _require_admin_permission
from backend.modules.memberships.application.membership_service import (
    MembershipConflictError,
    MembershipNotFoundError,
    MembershipValidationError,
    change_membership_status,
    create_membership,
)

router = APIRouter(prefix="/api/v1/admin/identity", tags=["Administration - Users and Memberships"])


class UserCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=20)
    password: str = Field(min_length=12, max_length=1024)


class UserStatusInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool


class MembershipCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: int = Field(gt=0)
    status: str = Field(default="pending", pattern="^(pending|active)$")
    expires_at: datetime | None = None


class MembershipStatusInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str = Field(pattern="^(pending|active|suspended|revoked)$")


def _require_users_admin(
    actor: AttendanceAdminPrincipal = Depends(_require_admin_permission("identity.users.manage")),
) -> AttendanceAdminPrincipal:
    return actor


def _require_memberships_admin(
    actor: AttendanceAdminPrincipal = Depends(_require_admin_permission("identity.memberships.manage")),
) -> AttendanceAdminPrincipal:
    return actor


def _user_data(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "phone": user.phone,
        "is_active": user.is_active,
        "email_verified": user.email_verified_at is not None,
        "phone_verified": user.phone_verified_at is not None,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.get("/users")
def list_users(
    search: str | None = Query(default=None, max_length=254),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor: AttendanceAdminPrincipal = Depends(_require_users_admin),
):
    with SessionLocal() as db:
        statement = (
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.organization_id == actor.organization_id)
            .distinct()
            .order_by(User.id.desc())
            .limit(limit)
            .offset(offset)
        )
        if search:
            term = f"%{search.strip()}%"
            statement = statement.where(or_(User.email.ilike(term), User.phone.ilike(term)))
        users = db.scalars(statement).all()
        return {"items": [_user_data(user) for user in users], "limit": limit, "offset": offset}


@router.post("/users", status_code=201)
def create_user(
    payload: UserCreateInput,
    actor: AttendanceAdminPrincipal = Depends(_require_users_admin),
):
    try:
        with SessionLocal.begin() as db:
            user = create_account(
                db,
                email=payload.email,
                phone=payload.phone,
                password=payload.password,
            )
            result = _user_data(user)
        return result
    except AccountConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AccountValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Account storage is unavailable.") from exc


@router.patch("/users/{user_id}/status")
def change_user_status(
    user_id: int,
    payload: UserStatusInput,
    actor: AttendanceAdminPrincipal = Depends(_require_users_admin),
):
    with SessionLocal.begin() as db:
        user = db.scalar(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(User.id == user_id, Membership.organization_id == actor.organization_id)
        )
        if user is None:
            raise HTTPException(status_code=404, detail="User was not found in this organization.")
        user.is_active = payload.is_active
        revoked_sessions = revoke_all_sessions(db, user.id) if not payload.is_active else 0
        result = {**_user_data(user), "revoked_sessions": revoked_sessions}
    return result


@router.get("/memberships")
def list_memberships(
    actor: AttendanceAdminPrincipal = Depends(_require_memberships_admin),
):
    with SessionLocal() as db:
        rows = db.execute(
            select(Membership, User)
            .join(User, User.id == Membership.user_id)
            .where(Membership.organization_id == actor.organization_id)
            .order_by(Membership.id.desc())
        ).all()
        return [{
            "id": membership.id,
            "user_id": user.id,
            "email": user.email,
            "phone": user.phone,
            "user_is_active": user.is_active,
            "organization_id": membership.organization_id,
            "status": membership.status,
            "joined_at": membership.joined_at.isoformat() if membership.joined_at else None,
            "expires_at": membership.expires_at.isoformat() if membership.expires_at else None,
        } for membership, user in rows]


@router.post("/memberships", status_code=201)
def add_membership(
    payload: MembershipCreateInput,
    actor: AttendanceAdminPrincipal = Depends(_require_memberships_admin),
):
    try:
        with SessionLocal.begin() as db:
            membership = create_membership(
                db,
                user_id=payload.user_id,
                organization_id=actor.organization_id,
                status=payload.status,
                expires_at=payload.expires_at,
            )
            result = {
                "id": membership.id,
                "user_id": membership.user_id,
                "organization_id": membership.organization_id,
                "status": membership.status,
                "joined_at": membership.joined_at.isoformat() if membership.joined_at else None,
            }
        return result
    except MembershipConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except MembershipNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MembershipValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Membership storage is unavailable.") from exc


@router.patch("/memberships/{membership_id}/status")
def update_membership_status(
    membership_id: int,
    payload: MembershipStatusInput,
    actor: AttendanceAdminPrincipal = Depends(_require_memberships_admin),
):
    try:
        with SessionLocal.begin() as db:
            membership = db.scalar(
                select(Membership).where(
                    Membership.id == membership_id,
                    Membership.organization_id == actor.organization_id,
                )
            )
            if membership is None:
                raise HTTPException(status_code=404, detail="Membership was not found in this organization.")
            membership = change_membership_status(db, membership.id, payload.status)
            result = {
                "id": membership.id,
                "user_id": membership.user_id,
                "organization_id": membership.organization_id,
                "status": membership.status,
                "joined_at": membership.joined_at.isoformat() if membership.joined_at else None,
            }
        return result
    except MembershipValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Membership storage is unavailable.") from exc


@router.get("/roles")
def list_assignable_roles(
    actor: AttendanceAdminPrincipal = Depends(_require_admin_permission("roles.assign")),
):
    with SessionLocal() as db:
        roles = db.scalars(
            select(Role)
            .where(
                Role.is_active.is_(True),
                or_(Role.organization_id.is_(None), Role.organization_id == actor.organization_id),
            )
            .order_by(Role.name)
        ).all()
        result = []
        for role in roles:
            codes = db.scalars(
                select(Permission.code)
                .join(RolePermission, RolePermission.permission_id == Permission.id)
                .where(RolePermission.role_id == role.id)
                .order_by(Permission.code)
            ).all()
            result.append({
                "id": role.id,
                "code": role.code,
                "name": role.name,
                "organization_id": role.organization_id,
                "is_system": role.is_system,
                "permissions": list(codes),
            })
        return result
