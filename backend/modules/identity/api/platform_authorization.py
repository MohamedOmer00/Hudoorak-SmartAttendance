"""Platform-only lifecycle authorization, deliberately separate from tenant RBAC."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.modules.identity.api.session_runtime import PlatformLifecycleUow


@dataclass(frozen=True, slots=True)
class PlatformAdminPrincipal:
    user_id: str
    permissions: frozenset[str]


def require_platform_permission(permission: str):
    async def dependency(uow: PlatformLifecycleUow) -> PlatformAdminPrincipal:
        context = uow.context
        if context is None or context.context_kind != "account_only":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="A dedicated account-only platform session is required.",
            )
        try:
            permissions = frozenset(
                uow.session.execute(
                    text("SELECT permission_key FROM security_trial.current_platform_permission_keys()")
                ).scalars().all()
            )
        except SQLAlchemyError:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Platform authorization is temporarily unavailable.",
            ) from None
        if permission not in permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This platform administration permission is required.",
            )
        return PlatformAdminPrincipal(
            user_id=str(context.user_id),
            permissions=permissions,
        )
    return dependency


PlatformAdmin = Annotated[
    PlatformAdminPrincipal,
    Depends(require_platform_permission("platform.users.manage")),
]
