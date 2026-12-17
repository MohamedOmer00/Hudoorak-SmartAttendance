"""Immutable, framework-free identity persistence records and commands."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from backend.modules.identity.domain.value_objects import (
    OpaqueReference,
    PasswordHash,
    SessionCredential,
    SessionCredentialDigest,
    SessionDescriptor,
)


@dataclass(frozen=True, slots=True)
class UserRecord:
    user_id: OpaqueReference
    status: str
    created_at: datetime
    updated_at: datetime
    activated_at: datetime | None = None
    closed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class UserAuthenticationRecord:
    """Authentication-only projection; keep it out of general profile responses."""

    user_id: OpaqueReference
    status: str
    password_hash: PasswordHash | None = field(repr=False)
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class NewUser:
    password_hash: PasswordHash | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class MembershipRecord:
    membership_id: OpaqueReference
    user_id: OpaqueReference
    organization_id: OpaqueReference
    branch_id: OpaqueReference | None
    status: str
    created_at: datetime
    updated_at: datetime
    started_at: datetime
    ended_at: datetime | None = None
    suspended_at: datetime | None = None
    ended_reason: str | None = None


@dataclass(frozen=True, slots=True)
class NewMembership:
    user_id: OpaqueReference
    organization_id: OpaqueReference
    branch_id: OpaqueReference | None = None


@dataclass(frozen=True, slots=True)
class IdentitySessionRecord:
    session_id: OpaqueReference
    user_id: OpaqueReference
    assurance_context: str
    active_membership_id: OpaqueReference | None
    context_version: int
    status: str
    created_at: datetime
    last_seen_at: datetime | None
    expires_at: datetime
    revoked_at: datetime | None
    device_summary: str | None
    rotated_at: datetime | None


@dataclass(frozen=True, slots=True)
class NewIdentitySession:
    user_id: OpaqueReference
    credential_digest: SessionCredentialDigest = field(repr=False)
    assurance_context: str
    expires_at: datetime
    active_membership_id: OpaqueReference | None = None
    device_summary: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.credential_digest, SessionCredentialDigest):
            raise ValueError("A typed SHA-256 session credential digest is required.")
        if (
            not isinstance(self.assurance_context, str)
            or not self.assurance_context
            or self.assurance_context != self.assurance_context.strip()
            or len(self.assurance_context) > 64
        ):
            raise ValueError("assurance_context must be a non-empty token of at most 64 characters.")
        if self.device_summary is not None and len(self.device_summary) > 255:
            raise ValueError("device_summary must be at most 255 characters.")
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("expires_at must be timezone-aware.")


@dataclass(frozen=True, slots=True)
class IssuedSession:
    """One-time issuance result; credential is never included in repr/log output."""

    credential: SessionCredential = field(repr=False)
    descriptor: SessionDescriptor

    def __post_init__(self) -> None:
        if not isinstance(self.credential, SessionCredential):
            raise ValueError("Issued session requires a typed opaque credential.")
        if not isinstance(self.descriptor, SessionDescriptor):
            raise ValueError("Issued session requires a trusted SessionDescriptor.")


@dataclass(frozen=True, slots=True)
class UserContactRecord:
    contact_id: OpaqueReference
    user_id: OpaqueReference
    channel: str
    value_raw: str = field(repr=False)
    value_normalized: str = field(repr=False)
    verified_at: datetime | None
    is_primary: bool
    created_at: datetime
    updated_at: datetime
    retired_at: datetime | None


@dataclass(frozen=True, slots=True)
class NewUserContact:
    user_id: OpaqueReference
    channel: str
    value_raw: str = field(repr=False)
    value_normalized: str = field(repr=False)

    def __post_init__(self) -> None:
        if self.channel not in {"email", "phone"}:
            raise ValueError("Contact channel must be email or phone.")
        for name, value in (
            ("value_raw", self.value_raw),
            ("value_normalized", self.value_normalized),
        ):
            if not isinstance(value, str) or not value or value != value.strip():
                raise ValueError(f"{name} must be a non-empty trimmed string.")
            if len(value) > 320:
                raise ValueError(f"{name} must be at most 320 characters.")
