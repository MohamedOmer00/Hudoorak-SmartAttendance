from __future__ import annotations

from fastapi import HTTPException, Request
from sqlalchemy import select

from backend.database import SessionLocal
from backend.models.branch import Branch
from backend.models.membership import Membership
from backend.models.organization import Organization
from backend.modules.accounts.application.session_service import (
    authenticate_session,
)
from backend.modules.authorization.application.authorization_service import (
    resolve_permissions,
)


def _positive_header_id(request: Request, name: str) -> int:
    raw_value = request.headers.get(name)

    if raw_value is None:
        raise HTTPException(
            status_code=403,
            detail=f"{name} header is required.",
        )

    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=403,
            detail=f"{name} must be a positive integer.",
        )

    if value < 1:
        raise HTTPException(
            status_code=403,
            detail=f"{name} must be a positive integer.",
        )

    return value


def _bearer_token(request: Request) -> str:
    authorization = request.headers.get("Authorization", "")
    scheme, separator, token = authorization.partition(" ")

    if (
        not separator
        or scheme.lower() != "bearer"
        or not token
        or token.strip() != token
    ):
        raise HTTPException(
            status_code=401,
            detail="A valid Bearer session token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return token


def resolve_attendance_admin_principal(request: Request):
    """
    Resolve a trusted attendance administrator identity.

    Organization and branch headers select a requested context only.
    They never grant access without a valid membership and permissions.
    A short-lived SQLAlchemy session is created for this request only.
    """

    from backend.modules.attendance.api import AttendanceAdminPrincipal

    token = _bearer_token(request)
    organization_id = _positive_header_id(
        request,
        "X-Organization-ID",
    )
    branch_id = _positive_header_id(
        request,
        "X-Branch-ID",
    )

    with SessionLocal() as db:
        authenticated_session = authenticate_session(db, token)

        if authenticated_session is None:
            raise HTTPException(
                status_code=401,
                detail="The session is invalid, expired, or revoked.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        user_id = authenticated_session.user_id

        organization = db.scalar(
            select(Organization).where(
                Organization.id == organization_id,
                Organization.status == "active",
            )
        )

        if organization is None:
            raise HTTPException(
                status_code=403,
                detail="The requested organization is unavailable or inactive.",
            )

        branch = db.scalar(
            select(Branch).where(
                Branch.id == branch_id,
                Branch.organization_id == organization_id,
                Branch.status == "active",
            )
        )

        if branch is None:
            raise HTTPException(
                status_code=403,
                detail="The requested organization or branch is unavailable.",
            )

        membership = db.scalar(
            select(Membership).where(
                Membership.user_id == user_id,
                Membership.organization_id == organization_id,
                Membership.status == "active",
            )
        )

        if membership is None:
            raise HTTPException(
                status_code=403,
                detail="The user has no active membership in this organization.",
            )

        permissions = resolve_permissions(
            db=db,
            user_id=user_id,
            organization_id=organization_id,
            branch_id=branch_id,
        )

        return AttendanceAdminPrincipal(
            user_id=str(user_id),
            organization_id=organization_id,
            branch_id=branch_id,
            permissions=permissions,
        )
