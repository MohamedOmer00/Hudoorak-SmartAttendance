"""Fail-closed FastAPI dependencies for trusted identity request context.

The application composition root must supply concrete HTTP credential extraction,
server-side session authentication and persistent Membership revalidation adapters.
The resolver adapters are created from the active UnitOfWork, so bootstrap reads,
tenant-context binding and later protected queries can share one transaction/session.
No cookie name, bearer scheme, session policy or database schema is assumed here.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Generator, Protocol

from fastapi import Depends, HTTPException, Request, status

from backend.modules.identity.application.request_context import (
    resolve_authenticated_session_context,
    resolve_request_authorization_subject,
)
from backend.modules.identity.domain.errors import (
    Conflict,
    DependencyUnavailable,
    Forbidden,
    IdentityError,
    NotFoundOrOutOfScope,
    PolicyUnavailable,
    Unauthenticated,
    ValidationFailed,
)
from backend.modules.identity.domain.value_objects import (
    AuthenticatedSessionContext,
    AuthorizationSubject,
    SessionCredential,
)
from backend.modules.identity.ports.contracts import (
    MembershipContextPort,
    SessionAuthenticatorPort,
)
from backend.modules.identity.ports.repositories import IdentityPersistenceUnitOfWorkPort


class SessionCredentialExtractor(Protocol):
    """Extract the opaque session secret from the configured HTTP credential channel.

    Concrete cookie/header behavior is intentionally injected after AUTH-OPEN-14.
    Implementations must not log or otherwise expose the secret.
    """

    def extract(self, request: Request) -> SessionCredential | None: ...


class IdentityRequestPortsFactory(Protocol):
    """Create identity read adapters bound to the active request UnitOfWork.

    Both returned adapters MUST use that UnitOfWork's Session/Connection. This keeps
    authoritative Session and Membership bootstrap reads in the transaction that
    receives the tenant context. They must not open independent Engine connections.
    """

    def for_unit_of_work(
        self, unit_of_work: IdentityPersistenceUnitOfWorkPort
    ) -> tuple[SessionAuthenticatorPort, MembershipContextPort]: ...


@dataclass(frozen=True, slots=True)
class AuthenticatedSessionRequest:
    """Self-scoped authenticated request; no tenant context has been bound."""

    unit_of_work: IdentityPersistenceUnitOfWorkPort
    context: AuthenticatedSessionContext


@dataclass(frozen=True, slots=True)
class IdentityRequestRuntime:
    credential_extractor: SessionCredentialExtractor
    request_ports_factory: IdentityRequestPortsFactory
    unit_of_work_factory: Callable[[], IdentityPersistenceUnitOfWorkPort]


def _runtime_from_request(request: Request) -> IdentityRequestRuntime:
    runtime = getattr(request.app.state, "identity_request_runtime", None)
    if not isinstance(runtime, IdentityRequestRuntime):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "IDENTITY_RUNTIME_UNAVAILABLE"},
        )
    return runtime


def _http_error(error: IdentityError) -> HTTPException:
    if isinstance(error, Unauthenticated):
        code, http_status = "AUTHENTICATION_REQUIRED", status.HTTP_401_UNAUTHORIZED
    elif isinstance(error, NotFoundOrOutOfScope):
        code, http_status = "RESOURCE_NOT_FOUND", status.HTTP_404_NOT_FOUND
    elif isinstance(error, (Forbidden, ValidationFailed)):
        code, http_status = "ACCESS_DENIED", status.HTTP_403_FORBIDDEN
    elif isinstance(error, Conflict):
        code, http_status = "IDENTITY_CONTEXT_CONFLICT", status.HTTP_409_CONFLICT
    elif isinstance(error, (DependencyUnavailable, PolicyUnavailable)):
        code, http_status = "IDENTITY_PROVIDER_UNAVAILABLE", status.HTTP_503_SERVICE_UNAVAILABLE
    else:
        code, http_status = "IDENTITY_REQUEST_REJECTED", status.HTTP_403_FORBIDDEN
    return HTTPException(status_code=http_status, detail={"code": code})


def get_authenticated_session_request(
    request: Request,
) -> Generator[AuthenticatedSessionRequest, None, None]:
    """Authenticate User + Session for self-scoped operations before Membership selection.

    The yielded UnitOfWork remains active for the endpoint. This dependency does not
    bind tenant GUCs: callers must restrict work to owner-scoped identity repositories
    and must not use it for institution/branch resource queries.
    """
    runtime = _runtime_from_request(request)
    try:
        credential = runtime.credential_extractor.extract(request)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTHENTICATION_REQUIRED"},
        ) from exc
    if not isinstance(credential, SessionCredential):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTHENTICATION_REQUIRED"},
        )

    unit_of_work = runtime.unit_of_work_factory()
    with unit_of_work:
        try:
            session_authenticator, _ = (
                runtime.request_ports_factory.for_unit_of_work(unit_of_work)
            )
            context = resolve_authenticated_session_context(
                credential,
                session_authenticator=session_authenticator,
            )
        except IdentityError as exc:
            raise _http_error(exc) from exc

        yield AuthenticatedSessionRequest(
            unit_of_work=unit_of_work,
            context=context,
        )


def get_authenticated_session_context(
    authenticated_request: AuthenticatedSessionRequest = Depends(
        get_authenticated_session_request
    ),
) -> AuthenticatedSessionContext:
    """Return User + Session identity for owner-scoped, non-tenant operations."""
    return authenticated_request.context


def get_identity_unit_of_work(
    request: Request,
) -> Generator[IdentityPersistenceUnitOfWorkPort, None, None]:
    """Authenticate, revalidate Membership and bind context inside one UnitOfWork."""
    runtime = _runtime_from_request(request)
    try:
        credential = runtime.credential_extractor.extract(request)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTHENTICATION_REQUIRED"},
        ) from exc
    if not isinstance(credential, SessionCredential):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTHENTICATION_REQUIRED"},
        )

    unit_of_work = runtime.unit_of_work_factory()
    with unit_of_work:
        try:
            session_authenticator, membership_context = (
                runtime.request_ports_factory.for_unit_of_work(unit_of_work)
            )
            subject = resolve_request_authorization_subject(
                credential,
                session_authenticator=session_authenticator,
                membership_context=membership_context,
            )
            unit_of_work.bind_tenant_context(subject)
        except IdentityError as exc:
            # Raising inside the context manager makes the UnitOfWork roll back.
            raise _http_error(exc) from exc

        yield unit_of_work


def get_authorization_subject(
    unit_of_work: IdentityPersistenceUnitOfWorkPort = Depends(get_identity_unit_of_work),
) -> AuthorizationSubject:
    """Expose the subject already resolved and bound by the request UnitOfWork."""
    subject = getattr(unit_of_work, "bound_subject", None)
    if not isinstance(subject, AuthorizationSubject):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "IDENTITY_CONTEXT_NOT_BOUND"},
        )
    return subject
