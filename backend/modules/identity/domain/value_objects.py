"""Small, framework-free identity value objects.

Identifier physical formats, contact normalization and security-policy values remain
open decisions. References therefore stay opaque strings; this module does not
normalize, infer, truncate, or reinterpret them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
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


@dataclass(frozen=True, slots=True)
class ResourceScope:
    organization_id: OpaqueReference
    branch_id: OpaqueReference | None = None


@dataclass(frozen=True, slots=True)
class UserPrincipal:
    user_id: OpaqueReference
    assurance_context: str


@dataclass(frozen=True, slots=True)
class SessionPrincipal:
    session_id: OpaqueReference
    user_id: OpaqueReference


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
class SessionDescriptor:
    session_id: OpaqueReference
    user_id: OpaqueReference
    assurance_context: str
    active_membership_id: OpaqueReference | None = None


@dataclass(frozen=True, slots=True)
class SessionSummary:
    session_id: OpaqueReference
    user_id: OpaqueReference
    is_current: bool
    created_at: datetime
    last_seen_at: datetime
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
