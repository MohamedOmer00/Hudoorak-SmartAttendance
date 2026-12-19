"""Platform-only lifecycle authorization, deliberately separate from tenant RBAC."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import Annotated

from fastapi import HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.modules.identity.api.session_runtime import SESSION_COOKIE_NAME
from backend.modules.identity.domain.errors import DependencyUnavailable, Unauthenticated, ValidationFailed
from backend.modules.identity.domain.value_objects import SessionCredential
from backend.modules.identity.infrastructure.capability_uow import SqlAlchemyCapabilityUnitOfWorkFactory


@dataclass(frozen=True, slots=True)
class PlatformAdminPrincipal:
    user_id: str
    permissions: frozenset[str]


def execute_platform_lifecycle_command(
    request: Request,
    *,
    permission: str,
    csrf_token: str,
    statement,
    parameters: dict[str, object],
) -> dict[str, object]:
    """Run a platform mutation in one exclusive-gated, Bootstrap-bound transaction."""
    factory = getattr(request.app.state, "identity_uow_factory", None)
    if not isinstance(factory, SqlAlchemyCapabilityUnitOfWorkFactory):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Identity request runtime is not configured.",
        )
    credential = request.cookies.get(SESSION_COOKIE_NAME)
    if not credential:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
        )

    try:
        with factory() as uow:
            # This happens before Bootstrap so no shared lifecycle lock needs upgrading.
            uow.acquire_platform_lifecycle_gate()
            uow.bootstrap(SessionCredential(credential))
            if not isinstance(csrf_token, str) or not csrf_token.strip():
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="A valid CSRF proof is required.",
                )
            csrf_valid = uow.session.execute(
                text("SELECT private_auth.verify_current_csrf_digest(:digest)"),
                {"digest": hashlib.sha256(csrf_token.encode("utf-8")).digest()},
            ).scalar_one()
            if not csrf_valid:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="A valid CSRF proof is required.",
                )
            context = uow.context
            if context is None or context.context_kind != "account_only":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="A dedicated account-only platform session is required.",
                )
            permissions = frozenset(
                uow.session.execute(
                    text("SELECT permission_key FROM security_trial.current_platform_permission_keys()")
                ).scalars().all()
            )
            if permission not in permissions:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="This platform administration permission is required.",
                )
            row = uow.session.execute(statement, parameters).mappings().one_or_none()
            if row is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="The requested lifecycle transition could not be applied.",
                )
            return dict(row)
    except HTTPException:
        raise
    except Unauthenticated:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The session is invalid or no longer eligible.",
        ) from None
    except ValidationFailed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The identity context is not permitted.",
        ) from None
    except DependencyUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Identity persistence is temporarily unavailable.",
        ) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Platform lifecycle persistence is temporarily unavailable.",
        ) from None
