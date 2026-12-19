"""FastAPI request integration for the REM-001 capability UnitOfWork.

The database capability is established and consumed inside one request-scoped
transaction. No identity, tenant, or role identifiers are accepted from headers
or request bodies. The raw session credential is read only from the HttpOnly
cookie and is never copied to request.state or logs.
"""
from __future__ import annotations

from collections.abc import Iterator
import os
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from backend.modules.identity.infrastructure.postgres_login import SqlAlchemyPostgresLoginStore
from backend.modules.identity.domain.errors import (
    DependencyUnavailable,
    Unauthenticated,
    ValidationFailed,
)
from backend.modules.identity.infrastructure.capability_uow import (
    SqlAlchemyCapabilityUnitOfWork,
    SqlAlchemyCapabilityUnitOfWorkFactory,
)
from backend.modules.identity.infrastructure.session_lifecycle import (
    SqlAlchemyPostgresSessionLifecycle,
)
from backend.modules.identity.domain.value_objects import SessionCredential

SESSION_COOKIE_NAME = "hudoorak_session"
CSRF_COOKIE_NAME = "hudoorak_csrf"

router = APIRouter(prefix="/api/identity", tags=["identity-session"])



class LoginInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    identifier: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


@router.post("/session/login")
def login(
    payload: LoginInput,
    request: Request,
    response: Response,
) -> dict[str, object]:
    """Verify a canonical email/E.164 phone with Argon2id, then issue an opaque Session."""
    try:
        normalized_identifier = SqlAlchemyPostgresLoginStore.normalize_identifier(
            payload.identifier
        )
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Enter a valid email address or international phone number.",
        ) from None

    store = getattr(request.app.state, "identity_login_store", None)
    if store is None:
        if getattr(request.app.state, "identity_uow_factory", None) is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="PostgreSQL Identity login is not configured.",
            )
        session_factory = getattr(request.app.state, "identity_login_session_factory", None)
        if session_factory is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Identity login persistence is not configured.",
            )
        policy_version = os.getenv("HUDOORAK_SESSION_POLICY_VERSION")
        if not policy_version:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Identity login policy is not configured.",
            )
        try:
            store = SqlAlchemyPostgresLoginStore(
                session_factory,
                session_policy_version=policy_version,
                idle_seconds=int(os.getenv("HUDOORAK_SESSION_IDLE_SECONDS", "1800")),
                absolute_seconds=int(os.getenv("HUDOORAK_SESSION_ABSOLUTE_SECONDS", "28800")),
            )
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Identity login policy is invalid.",
            ) from None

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
        throttle = store.begin_login_attempt(normalized_identifier)
        if throttle.is_blocked:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Try again later.",
                headers={"Retry-After": str(max(1, throttle.retry_after_seconds))},
            )
        credential = store.lookup(normalized_identifier)
        if credential is None or credential.account_state != "active":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="The supplied credentials are invalid.",
            )
        if not hasher.verify(payload.password, credential.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="The supplied credentials are invalid.",
            )
        issued = store.issue_verified_session(credential, normalized_identifier)
    except PasswordHashingUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password verification is temporarily unavailable.",
        ) from None
    except Unauthenticated:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The supplied credentials are invalid.",
        ) from None
    except DependencyUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Identity persistence is temporarily unavailable.",
        ) from None

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=issued.session_secret,
        max_age=1800,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=issued.csrf_token,
        max_age=1800,
        httponly=False,
        secure=True,
        samesite="strict",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return {"authenticated": True, "session_id": str(issued.session_id)}


def get_capability_uow(request: Request) -> Iterator[SqlAlchemyCapabilityUnitOfWork]:
    """Bind the verified DB capability to the current FastAPI request only."""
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

    # Keep the UoW open while the endpoint executes. Bootstrap and all protected
    # repository operations therefore share one SQLAlchemy Session, Connection,
    # PostgreSQL transaction and transaction-bound capability.
    from backend.modules.identity.domain.value_objects import SessionCredential

    try:
        with factory() as uow:
            uow.bootstrap(SessionCredential(credential))
            yield uow
    except Unauthenticated as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The session is invalid or no longer eligible.",
        ) from exc
    except ValidationFailed as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The identity context is not permitted.",
        ) from exc
    except DependencyUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Identity persistence is temporarily unavailable.",
        ) from exc


CapabilityUow = Annotated[
    SqlAlchemyCapabilityUnitOfWork,
    Depends(get_capability_uow),
]

def get_platform_lifecycle_uow(
    request: Request,
) -> Iterator[SqlAlchemyCapabilityUnitOfWork]:
    """Acquire the exclusive global lifecycle gate before Bootstrap and authorization."""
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
            # Bootstrap itself takes the shared form of this lock. Holding the
            # exclusive form first drains in-flight capabilities and prevents new
            # ones until the state transition commits.
            uow.acquire_platform_lifecycle_gate()
            uow.bootstrap(SessionCredential(credential))
            yield uow
    except Unauthenticated as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The session is invalid or no longer eligible.",
        ) from exc
    except ValidationFailed as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The identity context is not permitted.",
        ) from exc
    except DependencyUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Identity persistence is temporarily unavailable.",
        ) from exc


PlatformLifecycleUow = Annotated[
    SqlAlchemyCapabilityUnitOfWork,
    Depends(get_platform_lifecycle_uow),
]


@router.get("/session/context")
def read_session_context(uow: CapabilityUow) -> dict[str, object]:
    """Return the authenticated context; never accept scope from the caller."""
    context = uow.context
    if context is None:
        # Defensive invariant: the dependency must have completed Bootstrap.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
        )
    return {
        "session_id": str(context.session_id),
        "user_id": str(context.user_id),
        "membership_id": str(context.membership_id) if context.membership_id is not None else None,
        "context_kind": context.context_kind,
        "scope_type": context.scope_type,
        "organization_id": context.organization_id,
        "branch_id": context.branch_id,
        "context_version": context.context_version,
    }



@router.get("/session/account-context")
def read_account_only_context(uow: CapabilityUow) -> dict[str, object]:
    """Self-owned account endpoint; a tenant capability is deliberately insufficient."""
    row = uow.session.execute(
        text("SELECT user_id, session_id FROM private_auth.current_account_context()")
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint requires an account-only Session context.",
        )
    return {
        "user_id": str(row["user_id"]),
        "session_id": str(row["session_id"]),
    }


@router.post("/session/rotate")
def rotate_session(
    request: Request,
    response: Response,
    uow: CapabilityUow,
    csrf_token: str = Header(..., alias="X-CSRF-Token"),
) -> dict[str, object]:
    """Rotate the current session only; old secret becomes unusable at commit."""
    current_secret = request.cookies.get(SESSION_COOKIE_NAME)
    if not current_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
        )
    rotated = SqlAlchemyPostgresSessionLifecycle().rotate(
        uow.session,
        SessionCredential(current_secret),
        csrf_token,
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=rotated.session_secret,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=rotated.csrf_token,
        httponly=False,
        secure=True,
        samesite="strict",
        path="/",
    )
    return {
        "rotated": True,
        "session_id": str(rotated.session_id),
        "secret_version": rotated.secret_version,
    }


@router.post("/session/revoke")
def revoke_session(
    request: Request,
    response: Response,
    uow: CapabilityUow,
    csrf_token: str = Header(..., alias="X-CSRF-Token"),
) -> dict[str, object]:
    """Revoke only the current session and expire both browser cookies."""
    current_secret = request.cookies.get(SESSION_COOKIE_NAME)
    if not current_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
        )
    revoked = SqlAlchemyPostgresSessionLifecycle().revoke(
        uow.session,
        SessionCredential(current_secret),
        csrf_token,
    )
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/",
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        httponly=False,
        secure=True,
        samesite="strict",
        path="/",
    )
    return {"revoked": True, "session_id": str(revoked.session_id)}
