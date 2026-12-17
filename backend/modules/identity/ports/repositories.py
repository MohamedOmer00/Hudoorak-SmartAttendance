"""Purpose-specific persistence repository and composed Unit of Work ports."""
from __future__ import annotations

from datetime import datetime
from typing import Protocol, Sequence, runtime_checkable

from backend.modules.identity.domain.records import (
    IdentitySessionRecord,
    MembershipRecord,
    NewIdentitySession,
    NewMembership,
    NewUser,
    NewUserContact,
    UserAuthenticationRecord,
    UserContactRecord,
    UserRecord,
)
from backend.modules.identity.domain.value_objects import (
    AuthorizationSubject,
    OpaqueReference,
    SessionCredentialDigest,
)
from backend.modules.identity.ports.contracts import UnitOfWorkPort


@runtime_checkable
class UserRepositoryPort(Protocol):
    def get_by_id(self, user_id: OpaqueReference) -> UserRecord | None: ...

    def get_for_authentication(
        self, user_id: OpaqueReference
    ) -> UserAuthenticationRecord | None: ...

    def add(self, new_user: NewUser) -> UserRecord: ...

    def transition_status(
        self,
        user_id: OpaqueReference,
        expected_status: str,
        new_status: str,
        changed_at: datetime,
    ) -> UserRecord | None: ...


@runtime_checkable
class MembershipRepositoryPort(Protocol):
    def list_for_user(self, user_id: OpaqueReference) -> Sequence[MembershipRecord]: ...

    def get_for_user(
        self, user_id: OpaqueReference, membership_id: OpaqueReference
    ) -> MembershipRecord | None: ...

    def get_eligible_for_user(
        self, user_id: OpaqueReference, membership_id: OpaqueReference
    ) -> MembershipRecord | None: ...

    def add(self, new_membership: NewMembership) -> MembershipRecord: ...

    def transition_status(
        self,
        user_id: OpaqueReference,
        membership_id: OpaqueReference,
        expected_status: str,
        new_status: str,
        changed_at: datetime,
        ended_reason: str | None = None,
    ) -> MembershipRecord | None: ...


@runtime_checkable
class IdentitySessionRepositoryPort(Protocol):
    def add(self, new_session: NewIdentitySession) -> IdentitySessionRecord: ...

    def get_active_by_digest(
        self, digest: SessionCredentialDigest, now: datetime
    ) -> IdentitySessionRecord | None: ...

    def get_for_user(
        self, user_id: OpaqueReference, session_id: OpaqueReference
    ) -> IdentitySessionRecord | None: ...

    def compare_and_set_membership_context(
        self,
        user_id: OpaqueReference,
        session_id: OpaqueReference,
        expected_context_version: int,
        membership_id: OpaqueReference | None,
        changed_at: datetime,
    ) -> IdentitySessionRecord | None: ...

    def list_active_for_user(
        self, user_id: OpaqueReference, now: datetime
    ) -> Sequence[IdentitySessionRecord]: ...

    def rotate_credential(
        self,
        user_id: OpaqueReference,
        session_id: OpaqueReference,
        expected_digest: SessionCredentialDigest,
        replacement_digest: SessionCredentialDigest,
        rotated_at: datetime,
    ) -> IdentitySessionRecord | None: ...

    def touch_active(
        self, user_id: OpaqueReference, session_id: OpaqueReference, seen_at: datetime
    ) -> bool: ...

    def revoke_for_user(
        self, user_id: OpaqueReference, session_id: OpaqueReference, revoked_at: datetime
    ) -> bool: ...

    def revoke_all_for_user(
        self,
        user_id: OpaqueReference,
        revoked_at: datetime,
        except_session_id: OpaqueReference | None = None,
    ) -> int: ...


@runtime_checkable
class UserContactRepositoryPort(Protocol):
    def add_pending(self, new_contact: NewUserContact) -> UserContactRecord: ...

    def list_for_user(
        self, user_id: OpaqueReference, channel: str | None = None
    ) -> Sequence[UserContactRecord]: ...

    def claim_verified(
        self,
        user_id: OpaqueReference,
        contact_id: OpaqueReference,
        normalized_value: str,
        verified_at: datetime,
    ) -> UserContactRecord | None: ...

    def set_primary(
        self, user_id: OpaqueReference, channel: str, contact_id: OpaqueReference
    ) -> UserContactRecord | None: ...

    def retire(
        self, user_id: OpaqueReference, contact_id: OpaqueReference, retired_at: datetime
    ) -> bool: ...


@runtime_checkable
class IdentityPersistenceUnitOfWorkPort(UnitOfWorkPort, Protocol):
    """Application boundary exposing repositories, never SQLAlchemy Session/Engine."""

    @property
    def users(self) -> UserRepositoryPort: ...

    @property
    def memberships(self) -> MembershipRepositoryPort: ...

    @property
    def sessions(self) -> IdentitySessionRepositoryPort: ...

    @property
    def contacts(self) -> UserContactRepositoryPort: ...

    def flush(self) -> None: ...

    def bind_tenant_context(self, subject: AuthorizationSubject) -> None: ...
