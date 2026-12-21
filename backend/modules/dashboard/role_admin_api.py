from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.models.membership import Membership
from backend.models.membership_role import MembershipRole
from backend.models.permission import Permission
from backend.models.role import Role
from backend.models.role_permission import RolePermission
from backend.modules.attendance.api import AttendanceAdminPrincipal, _require_admin_permission
from backend.modules.authorization.application.authorization_service import resolve_permissions
from backend.modules.authorization.application.role_assignment_service import (
    RoleAssignmentConflictError, RoleAssignmentNotFoundError,
    RoleAssignmentValidationError, grant_role, revoke_role,
)

router = APIRouter(prefix="/api/v1/admin/identity", tags=["Administration - Roles and Permissions"])


class CustomRoleInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=2, max_length=80, pattern=r"^[a-z][a-z0-9_.-]*$")
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    permissions: list[str] = Field(default_factory=list, max_length=100)


class CustomRoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool = True
    permissions: list[str] = Field(default_factory=list, max_length=100)


class RoleAssignInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    membership_id: int = Field(gt=0)
    role_id: int = Field(gt=0)
    branch_id: int | None = Field(default=None, gt=0)


def _actor_permissions(db, actor: AttendanceAdminPrincipal) -> set[str]:
    return set(resolve_permissions(db, int(actor.user_id), actor.organization_id, actor.branch_id))


def _permission_ids(db, codes: list[str], actor_permissions: set[str]) -> list[int]:
    normalized = list(dict.fromkeys(code.strip() for code in codes if code.strip()))
    if not set(normalized).issubset(actor_permissions):
        raise HTTPException(status_code=403, detail="لا يمكنك منح صلاحيات لا تملكها في السياق الحالي.")
    rows = db.scalars(select(Permission).where(Permission.code.in_(normalized))).all() if normalized else []
    found = {row.code: row.id for row in rows}
    missing = set(normalized) - set(found)
    if missing:
        raise HTTPException(status_code=422, detail={"unknown_permissions": sorted(missing)})
    return [found[code] for code in normalized]


@router.get("/role-assignments")
def list_role_assignments(
    membership_id: int,
    actor: AttendanceAdminPrincipal = Depends(_require_admin_permission("roles.assign")),
):
    with SessionLocal() as db:
        membership = db.scalar(select(Membership).where(
            Membership.id == membership_id,
            Membership.organization_id == actor.organization_id,
        ))
        if membership is None:
            raise HTTPException(status_code=404, detail="العضوية غير موجودة في المؤسسة الحالية.")
        rows = db.execute(
            select(MembershipRole, Role)
            .join(Role, Role.id == MembershipRole.role_id)
            .where(
                MembershipRole.membership_id == membership.id,
                MembershipRole.organization_id == actor.organization_id,
                MembershipRole.revoked_at.is_(None),
            )
            .order_by(MembershipRole.id.desc())
        ).all()
        return {"items": [{
            "assignment_id": assignment.id,
            "membership_id": assignment.membership_id,
            "role_id": role.id,
            "role_code": role.code,
            "role_name": role.name,
            "branch_id": assignment.branch_id,
            "scope": "organization" if assignment.branch_id is None else "branch",
            "granted_at": assignment.granted_at.isoformat() if assignment.granted_at else None,
            "expires_at": assignment.expires_at.isoformat() if assignment.expires_at else None,
        } for assignment, role in rows]}


@router.post("/role-assignments", status_code=201)
def assign_role(
    payload: RoleAssignInput,
    actor: AttendanceAdminPrincipal = Depends(_require_admin_permission("roles.assign")),
):
    try:
        actor_id = int(actor.user_id)
        with SessionLocal.begin() as db:
            item = grant_role(
                db, membership_id=payload.membership_id, role_id=payload.role_id,
                branch_id=payload.branch_id, granted_by=actor_id,
                actor_user_id=actor_id, organization_id=actor.organization_id,
                actor_branch_id=actor.branch_id,
            )
            return {"assignment_id": item.id, "membership_id": item.membership_id,
                    "role_id": item.role_id, "branch_id": item.branch_id}
    except RoleAssignmentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RoleAssignmentValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RoleAssignmentConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="هوية المستخدم غير صالحة.") from exc


@router.post("/role-assignments/{assignment_id}:revoke")
def revoke_role_assignment(
    assignment_id: int,
    actor: AttendanceAdminPrincipal = Depends(_require_admin_permission("roles.assign")),
):
    try:
        with SessionLocal.begin() as db:
            item = revoke_role(
                db, assignment_id, actor_user_id=int(actor.user_id),
                organization_id=actor.organization_id, actor_branch_id=actor.branch_id,
            )
            return {"assignment_id": item.id, "revoked_at": item.revoked_at.isoformat()}
    except RoleAssignmentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RoleAssignmentValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="هوية المستخدم غير صالحة.") from exc


@router.post("/roles", status_code=201)
def create_custom_role(
    payload: CustomRoleInput,
    actor: AttendanceAdminPrincipal = Depends(_require_admin_permission("roles.assign")),
):
    try:
        with SessionLocal.begin() as db:
            allowed = _actor_permissions(db, actor)
            permission_ids = _permission_ids(db, payload.permissions, allowed)
            role = Role(
                organization_id=actor.organization_id, code=payload.code,
                name=payload.name.strip(), description=payload.description,
                is_system=False, is_active=True,
            )
            db.add(role)
            db.flush()
            for permission_id in permission_ids:
                db.add(RolePermission(role_id=role.id, permission_id=permission_id))
            db.flush()
            return {"id": role.id, "code": role.code, "name": role.name,
                    "permissions": payload.permissions, "is_system": False}
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="رمز الدور مستخدم بالفعل داخل المؤسسة.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="تعذر حفظ الدور.") from exc


@router.put("/roles/{role_id}")
def update_custom_role(
    role_id: int,
    payload: CustomRoleUpdate,
    actor: AttendanceAdminPrincipal = Depends(_require_admin_permission("roles.assign")),
):
    try:
        with SessionLocal.begin() as db:
            role = db.scalar(select(Role).where(
                Role.id == role_id,
                Role.organization_id == actor.organization_id,
                Role.is_system.is_(False),
            ))
            if role is None:
                raise HTTPException(status_code=404, detail="الدور المخصص غير موجود في المؤسسة الحالية.")
            allowed = _actor_permissions(db, actor)
            permission_ids = _permission_ids(db, payload.permissions, allowed)
            role.name = payload.name.strip()
            role.description = payload.description
            role.is_active = payload.is_active
            db.query(RolePermission).filter(RolePermission.role_id == role.id).delete(synchronize_session=False)
            for permission_id in permission_ids:
                db.add(RolePermission(role_id=role.id, permission_id=permission_id))
            db.flush()
            return {"id": role.id, "code": role.code, "name": role.name,
                    "is_active": role.is_active, "permissions": payload.permissions}
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="تعارض في صلاحيات الدور.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="تعذر تحديث الدور.") from exc


@router.get("/permissions")
def list_assignable_permissions(
    actor: AttendanceAdminPrincipal = Depends(_require_admin_permission("roles.assign")),
):
    with SessionLocal() as db:
        allowed = _actor_permissions(db, actor)
        rows = db.scalars(
            select(Permission).where(Permission.code.in_(allowed)).order_by(Permission.code)
        ).all() if allowed else []
        return [{"code": row.code, "name": row.name, "description": row.description} for row in rows]
