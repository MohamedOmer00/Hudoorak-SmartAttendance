from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from backend.database import SessionLocal
from backend.models.branch import Branch
from backend.models.membership import Membership
from backend.models.organization import Organization
from backend.models.user import User
from backend.modules.accounts.application.account_service import authenticate_account
from backend.modules.accounts.application.session_service import (
    authenticate_session,
    create_session,
    rotate_session,
    revoke_session,
)
from backend.modules.accounts.http_auth import (
    clear_session_cookies,
    get_request_session_token,
    require_cookie_csrf,
    set_csrf_cookie,
    set_session_cookies,
)
from backend.modules.authorization.application.authorization_service import (
    resolve_permissions,
)


router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


class LoginInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    identifier: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _require_active_session(db, token: str):
    session = authenticate_session(db, token)
    if session is None:
        raise HTTPException(
            status_code=401,
            detail="The session is invalid, expired, or revoked.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="The account is unavailable.")
    return session, user


def _user_payload(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "phone": user.phone,
        "is_active": user.is_active,
        "email_verified": user.email_verified_at is not None,
        "phone_verified": user.phone_verified_at is not None,
        "last_login_at": user.last_login_at,
    }


def _membership_payload(db, user_id: int, active_only: bool) -> list[dict]:
    statement = (
        select(Membership, Organization)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(Membership.user_id == user_id)
        .order_by(Organization.name)
    )
    if active_only:
        statement = statement.where(
            Membership.status == "active",
            Organization.status == "active",
        )

    rows = db.execute(statement).all()
    now = datetime.now(timezone.utc)
    result: list[dict] = []

    for membership, organization in rows:
        if membership.expires_at is not None and _as_utc(membership.expires_at) <= now:
            if active_only:
                continue

        branches = []
        if active_only:
            branches = db.scalars(
                select(Branch)
                .where(
                    Branch.organization_id == organization.id,
                    Branch.status == "active",
                )
                .order_by(Branch.name)
            ).all()

        result.append({
            "membership_id": membership.id,
            "organization_id": organization.id,
            "organization_name": organization.name,
            "organization_code": organization.code,
            "organization_status": organization.status,
            "membership_status": membership.status,
            "expires_at": membership.expires_at,
            "branches": [
                {
                    "id": branch.id,
                    "name": branch.name,
                    "code": branch.code,
                }
                for branch in branches
            ],
        })

    return result


@router.get("/csrf")
def csrf_token(request: Request, response: Response):
    """Provide the CSRF value to the same-origin browser application."""
    token = request.cookies.get("hudoorak_csrf")
    if not token:
        token = set_csrf_cookie(response)
    return {"csrf_token": token}


@router.post("/login")
def login(payload: LoginInput, response: Response):
    """
    Authenticate by email or phone and issue an HttpOnly browser session.

    The raw session token is never returned in JSON and is never logged.
    """
    with SessionLocal.begin() as db:
        user = authenticate_account(
            db,
            identifier=payload.identifier,
            password=payload.password,
        )
        if user is None:
            raise HTTPException(
                status_code=401,
                detail="The supplied sign-in details are incorrect.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        grant = create_session(db, user.id)

        result = {
            "authenticated": True,
            "user": _user_payload(user),
            "memberships": _membership_payload(db, user.id, active_only=False),
            "expires_at": grant.expires_at,
        }

    csrf = set_session_cookies(response, grant.token, grant.expires_at)
    result["csrf_token"] = csrf
    return result


@router.get("/me")
def current_user(request: Request):
    token, _ = get_request_session_token(request)
    with SessionLocal.begin() as db:
        session, user = _require_active_session(db, token)
        return {
            "authenticated": True,
            "user": _user_payload(user),
            "memberships": _membership_payload(db, user.id, active_only=False),
            "session": {
                "id": session.id,
                "expires_at": session.expires_at,
            },
        }


@router.get("/contexts")
def available_contexts(request: Request):
    token, _ = get_request_session_token(request)
    with SessionLocal.begin() as db:
        _, user = _require_active_session(db, token)
        return {
            "contexts": _membership_payload(
                db,
                user.id,
                active_only=True,
            )
        }


@router.get("/context")
def select_context(
    request: Request,
    organization_id: int = Query(gt=0),
    branch_id: int = Query(gt=0),
):
    token, _ = get_request_session_token(request)
    with SessionLocal.begin() as db:
        session, user = _require_active_session(db, token)

        organization = db.scalar(
            select(Organization).where(
                Organization.id == organization_id,
                Organization.status == "active",
            )
        )
        branch = db.scalar(
            select(Branch).where(
                Branch.id == branch_id,
                Branch.organization_id == organization_id,
                Branch.status == "active",
            )
        )
        if organization is None or branch is None:
            raise HTTPException(
                status_code=403,
                detail="The selected organization or branch is unavailable.",
            )

        membership = db.scalar(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.organization_id == organization_id,
                Membership.status == "active",
            )
        )
        if (
            membership is None
            or (
                membership.expires_at is not None
                and _as_utc(membership.expires_at) <= datetime.now(timezone.utc)
            )
        ):
            raise HTTPException(
                status_code=403,
                detail="An active membership is required for this organization.",
            )

        permissions = resolve_permissions(
            db=db,
            user_id=user.id,
            organization_id=organization_id,
            branch_id=branch_id,
        )
        return {
            "user_id": user.id,
            "membership_id": membership.id,
            "organization": {
                "id": organization.id,
                "name": organization.name,
                "code": organization.code,
            },
            "branch": {
                "id": branch.id,
                "name": branch.name,
                "code": branch.code,
            },
            "permissions": sorted(permissions),
            "session_expires_at": session.expires_at,
        }


@router.post("/refresh")
def refresh_session(request: Request, response: Response):
    token, cookie_auth = get_request_session_token(request)
    if cookie_auth:
        require_cookie_csrf(request)

    with SessionLocal.begin() as db:
        grant = rotate_session(db, token)
        if grant is None:
            raise HTTPException(
                status_code=401,
                detail="The session cannot be refreshed.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    csrf = set_session_cookies(response, grant.token, grant.expires_at)
    return {
        "authenticated": True,
        "expires_at": grant.expires_at,
        "csrf_token": csrf,
    }


@router.post("/logout")
def logout(request: Request, response: Response):
    authorization = request.headers.get("Authorization")
    cookie_token = request.cookies.get("hudoorak_session")
    token = None

    if authorization is not None or cookie_token:
        token, cookie_auth = get_request_session_token(request)
        if cookie_auth:
            require_cookie_csrf(request)

    if token:
        with SessionLocal.begin() as db:
            session = authenticate_session(db, token)
            if session is not None:
                revoke_session(db, session.user_id, session.id)

    clear_session_cookies(response)
    return {"authenticated": False, "logged_out": True}
