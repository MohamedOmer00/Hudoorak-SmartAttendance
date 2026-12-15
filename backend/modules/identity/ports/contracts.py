"""Typed service ports for the accepted HUD-BE-03.4 identity boundaries.

These protocols define seams only. Concrete security, provider and persistence
behavior remains blocked by the corresponding AUTH-OPEN decision and RG gate.
"""
from __future__ import annotations

from typing import Mapping, Protocol, Sequence, runtime_checkable

from backend.modules.identity.domain.value_objects import (
    ActiveMembershipContext,
    AuthorizationSubject,
    AuditEvent,
    AuthorizationDecision,
    ChallengeReference,
    ConsumeOutcome,
    InvitationReference,
    InvitationValidation,
    MfaChallenge,
    MfaOutcome,
    MembershipSummary,
    PasswordHash,
    RateLimitDecision,
    RegistrationDecision,
    RegistrationSubmission,
    ResourceScope,
    SessionCredential,
    SessionDescriptor,
    SessionPrincipal,
    SessionSummary,
    StudentRegistrationRequest,
    UserPrincipal,
    VerificationOutcome,
)


@runtime_checkable
class IdentityContextPort(Protocol):
    def current_user(self) -> UserPrincipal: ...

    def current_session(self) -> SessionPrincipal: ...


@runtime_checkable
class MembershipContextPort(Protocol):
    """Authoritative Membership read boundary.

    resolve_active must reload current persistence state on every protected request;
    enforce Membership ownership by the supplied authenticated User; reject suspended
    or ended memberships; verify the parent Organization is usable; and for Branch
    scope verify that the persisted Branch belongs to the same Organization. It must
    return the exact selected Membership only, never aggregate other memberships.
    """

    def list_for_user(self, user_id: str) -> Sequence[MembershipSummary]: ...

    def resolve_active(
        self, user_id: str, membership_id: str
    ) -> ActiveMembershipContext: ...

    def assert_scope(
        self, context: ActiveMembershipContext, resource_scope: ResourceScope
    ) -> None: ...


@runtime_checkable
class AuthorizationPort(Protocol):
    def require(
        self, subject: AuthorizationSubject, permission_key: str, scope: ResourceScope
    ) -> AuthorizationDecision: ...

    def can_delegate(
        self,
        grantor: AuthorizationSubject,
        permission_set: frozenset[str],
        scope: ResourceScope,
    ) -> AuthorizationDecision: ...


@runtime_checkable
class PasswordHasherPort(Protocol):
    def hash(self, plain_password: str) -> PasswordHash: ...

    def verify(self, plain_password: str, password_hash: PasswordHash) -> bool: ...

    def needs_rehash(self, password_hash: PasswordHash) -> bool: ...


@runtime_checkable
class ContactVerificationPort(Protocol):
    def issue(self, user_id: str, channel: str, purpose: str) -> ChallengeReference: ...

    def verify(
        self,
        challenge_reference: str,
        proof: str,
        user_id: str,
        channel: str,
        purpose: str,
    ) -> VerificationOutcome: ...


@runtime_checkable
class MfaVerifierPort(Protocol):
    def begin(
        self, user_id: str, purpose: str, assurance_context: str
    ) -> MfaChallenge: ...

    def verify(
        self, challenge_id: str, proof: str, user_id: str, purpose: str
    ) -> MfaOutcome: ...


@runtime_checkable
class SessionAuthenticatorPort(Protocol):
    """Authenticate an opaque HTTP credential against authoritative server-side state.

    Implementations must validate the credential verifier, active/revoked/expired
    Session state, account eligibility and the current selected Membership reference.
    They must return a fresh SessionDescriptor loaded from trusted persistence,
    including its current context_version, or None for an invalid credential. They
    must not derive User, Session or Membership identity from client claims.
    The FastAPI composition layer creates this adapter inside the request UnitOfWork.
    """

    def authenticate(
        self, credential: SessionCredential
    ) -> SessionDescriptor | None: ...


@runtime_checkable
class SessionStorePort(Protocol):
    def create(
        self,
        user_id: str,
        assurance_context: str,
        membership_context: str | None = None,
    ) -> SessionDescriptor: ...

    def get_current(self, session_reference: str) -> SessionDescriptor | None: ...

    def compare_and_set_membership_context(
        self,
        user_id: str,
        session_id: str,
        membership_id: str | None,
        expected_context_version: int,
    ) -> SessionDescriptor: ...

    def list_active(self, user_id: str) -> Sequence[SessionSummary]: ...

    def revoke(self, user_id: str, session_id: str) -> ConsumeOutcome: ...

    def revoke_all(
        self, user_id: str, except_session_id: str | None = None
    ) -> ConsumeOutcome: ...


@runtime_checkable
class InvitationTokenPort(Protocol):
    def issue(self, invitation_context: Mapping[str, str]) -> InvitationReference: ...

    def validate(
        self, reference: str, invitee_binding: Mapping[str, str]
    ) -> InvitationValidation: ...

    def consume(self, reference: str, user_id: str) -> ConsumeOutcome: ...

    def revoke(self, invitation_id: str, actor: UserPrincipal) -> None: ...


@runtime_checkable
class RegistrationReviewPort(Protocol):
    def submit(self, request: RegistrationSubmission) -> StudentRegistrationRequest: ...

    def get_pending(
        self, request_id: str, scope: ResourceScope
    ) -> StudentRegistrationRequest: ...

    def decide(
        self,
        request_id: str,
        reviewer: UserPrincipal,
        decision: str,
        reason: str,
    ) -> RegistrationDecision: ...


@runtime_checkable
class AuditWriterPort(Protocol):
    def append(self, event: AuditEvent) -> None: ...


@runtime_checkable
class RateLimitPolicyPort(Protocol):
    def check(
        self, subject: str, operation: str, context: Mapping[str, str]
    ) -> RateLimitDecision: ...

    def record_failure(
        self, subject: str, operation: str, context: Mapping[str, str]
    ) -> None: ...


@runtime_checkable
class UnitOfWorkPort(Protocol):
    """Transaction boundary; tenant binding must use the repository Session connection.

    Implementations bind one validated AuthorizationSubject for the active transaction.
    All repositories participating in that operation must share this UnitOfWork's
    Session/Connection. Binding is immutable until commit or rollback, and transaction-
    local context must not survive connection return to the pool.
    """

    def __enter__(self) -> UnitOfWorkPort: ...

    @property
    def bound_subject(self) -> AuthorizationSubject | None: ...

    def commit(self) -> None: ...

    def bind_tenant_context(self, subject: AuthorizationSubject) -> None: ...

    def rollback(self) -> None: ...

    def __exit__(self, exc_type, exc_value, traceback) -> bool | None: ...


@runtime_checkable
class CsrfPolicyPort(Protocol):
    def validate(
        self, session_reference: str, submitted_token: str, origin: str
    ) -> None: ...
