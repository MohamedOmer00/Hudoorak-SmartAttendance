"""Small, framework-free identity value objects.

Identifier physical formats, contact normalization and security-policy values remain
open decisions. References therefore stay opaque strings; this module does not
normalize, infer, truncate, or reinterpret them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Mapping


@dataclass(frozen=True, slots=True)
class OpaqueReference:
    """Opaque API/domain reference with no assumed UUID/integer representation."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not self.value.strip():
            raise ValueError("Reference must be a non-empty string.")
        if self.value != self.value.strip():
            raise ValueError("Reference must not contain surrounding whitespace.")


class ScopeKind(str, Enum):
    PLATFORM = "PLATFORM"
    ORGANIZATION = "ORGANIZATION"
    BRANCH = "BRANCH"


@dataclass(frozen=True, slots=True)
class ResourceScope:
    """Explicit scope discriminator; null tenant identifiers never imply PLATFORM."""

    organization_id: OpaqueReference | None = None
    branch_id: OpaqueReference | None = None
    kind: ScopeKind | None = None

    def __post_init__(self) -> None:
        kind = self.kind
        if kind is not None and not isinstance(kind, ScopeKind):
            try:
                kind = ScopeKind(kind)
            except (TypeError, ValueError) as exc:
                raise ValueError("Resource scope kind is not recognized.") from exc
            object.__setattr__(self, "kind", kind)
        if kind is None:
            if self.organization_id is None:
                raise ValueError("PLATFORM scope must be explicit via ResourceScope.platform().")
            kind = ScopeKind.BRANCH if self.branch_id is not None else ScopeKind.ORGANIZATION
            object.__setattr__(self, "kind", kind)

        if kind is ScopeKind.PLATFORM:
            if self.organization_id is not None or self.branch_id is not None:
                raise ValueError("PLATFORM scope cannot carry Organization or Branch identifiers.")
            return
        if self.organization_id is None:
            raise ValueError(f"{kind.value} scope requires an Organization identifier.")
        if kind is ScopeKind.ORGANIZATION and self.branch_id is not None:
            raise ValueError("ORGANIZATION scope cannot carry a Branch identifier.")
        if kind is ScopeKind.BRANCH and self.branch_id is None:
            raise ValueError("BRANCH scope requires a Branch identifier.")

    @classmethod
    def platform(cls) -> ResourceScope:
        return cls(kind=ScopeKind.PLATFORM)

    @classmethod
    def organization(cls, organization_id: OpaqueReference) -> ResourceScope:
        return cls(organization_id=organization_id, kind=ScopeKind.ORGANIZATION)

    @classmethod
    def branch(
        cls, organization_id: OpaqueReference, branch_id: OpaqueReference
    ) -> ResourceScope:
        return cls(
            organization_id=organization_id,
            branch_id=branch_id,
            kind=ScopeKind.BRANCH,
        )


@dataclass(frozen=True, slots=True)
class UserPrincipal:
    user_id: OpaqueReference
    assurance_context: str


@dataclass(frozen=True, slots=True)
class SessionPrincipal:
    session_id: OpaqueReference
    user_id: OpaqueReference
    active_membership_id: OpaqueReference | None = None
    context_version: int = 1

    def __post_init__(self) -> None:
        if (
            isinstance(self.context_version, bool)
            or not isinstance(self.context_version, int)
            or self.context_version < 1
        ):
            raise ValueError("Session principal context version must be a positive integer.")


@dataclass(frozen=True, slots=True)
class MembershipSummary:
    membership_id: OpaqueReference
    user_id: OpaqueReference
    organization_id: OpaqueReference
    branch_id: OpaqueReference | None
    status: str
    role_labels: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ActiveMembershipContext:
    membership_id: OpaqueReference
    user_id: OpaqueReference
    scope: ResourceScope
    status: str


@dataclass(frozen=True, slots=True)
class AuthorizationSubject:
    """One authenticated Session and exactly one selected Membership."""

    user: UserPrincipal
    session: SessionPrincipal
    membership: ActiveMembershipContext

    def __post_init__(self) -> None:
        user_id = self.user.user_id
        if self.session.user_id != user_id or self.membership.user_id != user_id:
            raise ValueError("Authorization subject User, Session and Membership must match.")
        if self.session.active_membership_id != self.membership.membership_id:
            raise ValueError("Authorization subject Membership must be selected by this Session.")
        if self.membership.status != "active":
            raise ValueError("Authorization subject requires an active Membership.")


@dataclass(frozen=True, slots=True)
class AuthenticatedSessionContext:
    """Authenticated global User + server-side Session before a Membership is selected."""

    user: UserPrincipal
    session: SessionPrincipal

    def __post_init__(self) -> None:
        if self.user.user_id != self.session.user_id:
            raise ValueError("Authenticated User and Session must refer to the same User.")


@dataclass(frozen=True, slots=True)
class AuthorizationDecision:
    allowed: bool
    reason_code: str


@dataclass(frozen=True, slots=True)
class PasswordHash:
    """Opaque hash container; never serialize or log this value."""

    value: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class ChallengeReference:
    challenge_id: OpaqueReference


@dataclass(frozen=True, slots=True)
class VerificationOutcome:
    verified: bool


@dataclass(frozen=True, slots=True)
class MfaChallenge:
    challenge_id: OpaqueReference
    user_id: OpaqueReference
    purpose: str


@dataclass(frozen=True, slots=True)
class MfaOutcome:
    verified: bool


@dataclass(frozen=True, slots=True)
class SessionCredential:
    """Opaque HTTP session secret; never expose it through repr/logging."""

    value: str = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not self.value.strip():
            raise ValueError("Session credential must be a non-empty string.")
        if self.value != self.value.strip():
            raise ValueError("Session credential must not contain surrounding whitespace.")



@dataclass(frozen=True, slots=True)
class SessionCredentialDigest:
    """SHA-256 verifier bytes; raw session credentials never reach persistence."""

    value: bytes = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.value, bytes) or len(self.value) != 32:
            raise ValueError("Session credential digest must contain exactly 32 bytes.")


@dataclass(frozen=True, slots=True)
class SessionDescriptor:
    session_id: OpaqueReference
    user_id: OpaqueReference
    assurance_context: str
    active_membership_id: OpaqueReference | None = None
    context_version: int = 1

    def __post_init__(self) -> None:
        if (
            not isinstance(self.assurance_context, str)
            or not self.assurance_context
            or self.assurance_context != self.assurance_context.strip()
            or len(self.assurance_context) > 64
        ):
            raise ValueError("Session assurance context must be a non-empty token of at most 64 characters.")
        if (
            isinstance(self.context_version, bool)
            or not isinstance(self.context_version, int)
            or self.context_version < 1
        ):
            raise ValueError("Session context version must be a positive integer.")


@dataclass(frozen=True, slots=True)
class SessionSummary:
    session_id: OpaqueReference
    user_id: OpaqueReference
    is_current: bool
    created_at: datetime
    last_seen_at: datetime | None
    device_summary: str | None = None


@dataclass(frozen=True, slots=True)
class InvitationReference:
    invitation_id: OpaqueReference
    secret: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class InvitationValidation:
    valid: bool
    reason_code: str


@dataclass(frozen=True, slots=True)
class ConsumeOutcome:
    consumed: bool


@dataclass(frozen=True, slots=True)
class RegistrationSubmission:
    user_id: OpaqueReference
    organization_id: OpaqueReference


@dataclass(frozen=True, slots=True)
class StudentRegistrationRequest:
    request_id: OpaqueReference
    user_id: OpaqueReference
    organization_id: OpaqueReference
    status: str


@dataclass(frozen=True, slots=True)
class RegistrationDecision:
    request_id: OpaqueReference
    reviewer_id: OpaqueReference
    decision: str
    status: str


@dataclass(frozen=True, slots=True)
class AuditEvent:
    action: str
    actor_id: OpaqueReference
    resource_type: str
    resource_id: OpaqueReference
    occurred_at: datetime
    metadata: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int | None = None
