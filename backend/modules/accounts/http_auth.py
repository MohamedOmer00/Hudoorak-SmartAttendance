from __future__ import annotations

import hmac
import os
import secrets
from datetime import datetime, timezone

from fastapi import HTTPException, Request, Response


SESSION_COOKIE_NAME = "hudoorak_session"
CSRF_COOKIE_NAME = "hudoorak_csrf"
COOKIE_SAMESITE = "lax"


def _secure_cookies() -> bool:
    environment_default = (
        "true" if os.getenv("HUDOORAK_ENV", "development").lower() == "production"
        else "false"
    )
    return os.getenv(
        "HUDOORAK_COOKIE_SECURE",
        environment_default,
    ).strip().lower() in {"1", "true", "yes", "on"}


def get_request_session_token(request: Request) -> tuple[str, bool]:
    """
    Return (token, is_cookie_auth).

    Bearer is retained for trusted non-browser clients. Browser sessions use
    the HttpOnly cookie and are protected by the CSRF double-submit token.
    """
    authorization = request.headers.get("Authorization")

    if authorization is not None:
        scheme, separator, token = authorization.partition(" ")
        if (
            not separator
            or scheme.lower() != "bearer"
            or not token
            or token.strip() != token
            or any(char.isspace() for char in token)
        ):
            raise HTTPException(
                status_code=401,
                detail="A valid Bearer session token is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return token, False

    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=401,
            detail="An authenticated session is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return token, True


def require_cookie_csrf(request: Request) -> None:
    """Validate the double-submit CSRF token for cookie-authenticated writes."""
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get("X-CSRF-Token")

    if (
        not cookie_token
        or not header_token
        or not hmac.compare_digest(cookie_token, header_token)
    ):
        raise HTTPException(
            status_code=403,
            detail="A valid CSRF token is required for this request.",
        )


def set_session_cookies(
    response: Response,
    session_token: str,
    expires_at: datetime,
) -> str:
    """Set an HttpOnly session cookie and return its paired CSRF token."""
    now = datetime.now(timezone.utc)
    expiry = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
    max_age = max(0, int((expiry - now).total_seconds()))
    csrf_token = secrets.token_urlsafe(32)
    secure = _secure_cookies()

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        max_age=max_age,
        expires=max_age,
        path="/",
        secure=secure,
        httponly=True,
        samesite=COOKIE_SAMESITE,
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=max_age,
        expires=max_age,
        path="/",
        secure=secure,
        httponly=False,
        samesite=COOKIE_SAMESITE,
    )
    return csrf_token


def set_csrf_cookie(response: Response, token: str | None = None) -> str:
    csrf_token = token or secrets.token_urlsafe(32)
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        path="/",
        secure=_secure_cookies(),
        httponly=False,
        samesite=COOKIE_SAMESITE,
    )
    return csrf_token


def clear_session_cookies(response: Response) -> None:
    secure = _secure_cookies()
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        secure=secure,
        httponly=True,
        samesite=COOKIE_SAMESITE,
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        secure=secure,
        httponly=False,
        samesite=COOKIE_SAMESITE,
    )
