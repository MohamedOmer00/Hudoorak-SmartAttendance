from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.modules.attendance.api import (
    AttendanceAdminPrincipal,
    _require_admin_permission,
)
from backend.modules.authorization.application.authorization_service import (
    PermissionDeniedError,
)
from backend.modules.authorization.application.role_assignment_service import (
    RoleAssignmentConflictError,
    RoleAssignmentNotFoundError,
    RoleAssignmentValidationError,
    grant_role,
    revoke_role,
)


router = APIRouter(
    prefix="/api/v1/admin/roles",
    tags=["Authorization - Role Assignments"],
)


class RoleAssignmentCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    membership_id: int = Field(gt=0)
    role_id: int = Field(gt=0)
    branch_id: int | None = Field(default=None, gt=0)
    expires_at: datetime | None = None


class RoleAssignmentOutput(BaseModel):
    assignment_id: int
    membership_id: int
    organization_id: int
    role_id: int
    branch_id: int | None
    granted_by: int
    granted_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None = None


@router.post(
    "/assignments",
    response_model=RoleAssignmentOutput,
    status_code=201,
    openapi_extra={
        "x-authz": "roles.assign; actor identity and organization/branch scope from trusted session context"
    },
)
def create_role_assignment(
    payload: RoleAssignmentCreateInput,
    actor: AttendanceAdminPrincipal = Depends(
        _require_admin_permission("roles.assign")
    ),
):
    try:
        actor_id = int(actor.user_id)
        with SessionLocal.begin() as db:
            item = grant_role(
                db,
                membership_id=payload.membership_id,
                role_id=payload.role_id,
                branch_id=payload.branch_id,
                granted_by=actor_id,
                expires_at=payload.expires_at,
                actor_user_id=actor_id,
                organization_id=actor.organization_id,
                actor_branch_id=actor.branch_id,
            )
            result = RoleAssignmentOutput(
                assignment_id=item.id,
                membership_id=item.membership_id,
                organization_id=item.organization_id,
                role_id=item.role_id,
                branch_id=item.branch_id,
                granted_by=item.granted_by,
                granted_at=item.granted_at,
                expires_at=item.expires_at,
                revoked_at=item.revoked_at,
            )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Authenticated user identity is invalid.") from exc
    except PermissionDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RoleAssignmentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RoleAssignmentValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RoleAssignmentConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (IntegrityError, SQLAlchemyError) as exc:
        raise HTTPException(status_code=503, detail="Role assignment storage is unavailable.") from exc


@router.post(
    "/assignments/{assignment_id}:revoke",
    response_model=RoleAssignmentOutput,
    openapi_extra={
        "x-authz": "roles.assign; actor identity and organization/branch scope from trusted session context"
    },
)
def revoke_role_assignment(
    assignment_id: int,
    actor: AttendanceAdminPrincipal = Depends(
        _require_admin_permission("roles.assign")
    ),
):
    try:
        actor_id = int(actor.user_id)
        with SessionLocal.begin() as db:
            item = revoke_role(
                db,
                assignment_id,
                actor_user_id=actor_id,
                organization_id=actor.organization_id,
                actor_branch_id=actor.branch_id,
            )
            result = RoleAssignmentOutput(
                assignment_id=item.id,
                membership_id=item.membership_id,
                organization_id=item.organization_id,
                role_id=item.role_id,
                branch_id=item.branch_id,
                granted_by=item.granted_by,
                granted_at=item.granted_at,
                expires_at=item.expires_at,
                revoked_at=item.revoked_at,
            )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Authenticated user identity is invalid.") from exc
    except PermissionDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RoleAssignmentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RoleAssignmentValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Role assignment storage is unavailable.") from exc
