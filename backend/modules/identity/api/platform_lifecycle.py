"""Platform lifecycle HTTP commands backed by a separate account-only authority."""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from backend.modules.identity.api.platform_authorization import (
    execute_platform_lifecycle_command,
)


router = APIRouter(prefix="/api/identity/platform", tags=["identity-platform-lifecycle"])


class UserStateChangeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_state: Literal["active", "suspended", "disabled"]
    reason: str = Field(min_length=1, max_length=500)


class PasswordResetInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_password: str = Field(min_length=12, max_length=1024)
    reason: str = Field(min_length=1, max_length=500)


class OrganizationStateChangeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_status: Literal["active", "inactive", "suspended"]
    reason: str = Field(min_length=1, max_length=500)


class BranchStateChangeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_status: Literal["active", "inactive", "suspended"]
    reason: str = Field(min_length=1, max_length=500)


class MembershipStateChangeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_state: Literal["active", "suspended", "ended"]
    reason_code: str = Field(min_length=1, max_length=128)


@router.post("/users/{user_id}/state")
def transition_user_state(
    user_id: UUID,
    payload: UserStateChangeInput,
    request: Request,
    csrf_token: str = Header(..., alias="X-CSRF-Token"),
) -> dict[str, object]:
    row = execute_platform_lifecycle_command(
        request,
        permission="platform.users.manage",
        csrf_token=csrf_token,
        statement=text(
            """
            SELECT target_user_id, previous_state, new_state, new_credential_version
            FROM identity.transition_user_state(:target_user_id,:new_state,:reason)
            """
        ),
        parameters={
            "target_user_id": user_id,
            "new_state": payload.new_state,
            "reason": payload.reason,
        },
    )
    return {
        "user_id": str(row["target_user_id"]),
        "previous_state": row["previous_state"],
        "new_state": row["new_state"],
        "credential_version": row["new_credential_version"],
    }


@router.post("/users/{user_id}/password:reset")
def reset_user_password(
    user_id: UUID,
    payload: PasswordResetInput,
    request: Request,
    csrf_token: str = Header(..., alias="X-CSRF-Token"),
) -> dict[str, object]:
    from backend.modules.identity.infrastructure.argon2_password_hasher import PasswordHashingUnavailable
    hasher = getattr(request.app.state, "identity_password_hasher", None)
    if hasher is None:
        try:
            from backend.modules.identity.infrastructure.password_hasher_runtime import get_process_password_hasher
            hasher = get_process_password_hasher()
        except RuntimeError:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Password authentication is not configured.",
            ) from None
    try:
        password_hash = hasher.hash(payload.new_password)
    except PasswordHashingUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password hashing is temporarily unavailable.",
        ) from None

    row = execute_platform_lifecycle_command(
        request,
        permission="platform.credentials.reset",
        csrf_token=csrf_token,
        statement=text(
            """
            SELECT target_user_id, new_credential_version
            FROM identity.reset_user_password(:target_user_id,:new_password_hash,:reason)
            """
        ),
        parameters={
            "target_user_id": user_id,
            "new_password_hash": password_hash.value,
            "reason": payload.reason,
        },
    )
    return {
        "user_id": str(row["target_user_id"]),
        "credential_version": row["new_credential_version"],
        "sessions_revoked": True,
    }


@router.post("/organizations/{organization_id}/state")
def transition_organization_state(
    organization_id: int,
    payload: OrganizationStateChangeInput,
    request: Request,
    csrf_token: str = Header(..., alias="X-CSRF-Token"),
) -> dict[str, object]:
    row = execute_platform_lifecycle_command(
        request,
        permission="platform.organizations.manage",
        csrf_token=csrf_token,
        statement=text(
            """
            SELECT organization_id, previous_status, new_status
            FROM tenant.transition_organization_state(:organization_id,:new_status,:reason)
            """
        ),
        parameters={
            "organization_id": organization_id,
            "new_status": payload.new_status,
            "reason": payload.reason,
        },
    )
    return {
        "organization_id": row["organization_id"],
        "previous_status": row["previous_status"],
        "new_status": row["new_status"],
    }


@router.post("/organizations/{organization_id}/branches/{branch_id}/state")
def transition_branch_state(
    organization_id: int,
    branch_id: int,
    payload: BranchStateChangeInput,
    request: Request,
    csrf_token: str = Header(..., alias="X-CSRF-Token"),
) -> dict[str, object]:
    row = execute_platform_lifecycle_command(
        request,
        permission="platform.branches.manage",
        csrf_token=csrf_token,
        statement=text(
            """
            SELECT organization_id, branch_id, previous_status, new_status
            FROM tenant.transition_branch_state(
                :organization_id,:branch_id,:new_status,:reason
            )
            """
        ),
        parameters={
            "organization_id": organization_id,
            "branch_id": branch_id,
            "new_status": payload.new_status,
            "reason": payload.reason,
        },
    )
    return {
        "organization_id": row["organization_id"],
        "branch_id": row["branch_id"],
        "previous_status": row["previous_status"],
        "new_status": row["new_status"],
    }


@router.post("/memberships/{membership_id}/state")
def transition_membership_state(
    membership_id: UUID,
    payload: MembershipStateChangeInput,
    request: Request,
    csrf_token: str = Header(..., alias="X-CSRF-Token"),
) -> dict[str, object]:
    execute_platform_lifecycle_command(
        request,
        permission="platform.memberships.manage",
        csrf_token=csrf_token,
        statement=text(
            """
            SELECT identity.transition_membership_state(
                :membership_id,:new_state,:reason_code
            ) AS transitioned
            """
        ),
        parameters={
            "membership_id": membership_id,
            "new_state": payload.new_state,
            "reason_code": payload.reason_code,
        },
    )
    return {"membership_id": str(membership_id), "new_state": payload.new_state}
