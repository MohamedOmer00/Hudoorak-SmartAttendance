"""Explicit deterministic fakes for identity tests only.

Nothing in this module is imported by the running FastAPI application. These fakes
are not cryptographic implementations, real providers, production authorization,
or substitutes for PostgreSQL/session-store integration tests.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Mapping

from backend.modules.identity.domain.errors import (
    ChallengeExpired,
    ChallengeInvalid,
    Conflict,
    Forbidden,
    NotFoundOrOutOfScope,
    PolicyUnavailable,
    RateLimited,
    Unauthenticated,
    ValidationFailed,
)
from backend.modules.identity.domain.records import IssuedSession
from backend.modules.identity.domain.value_objects import (
    OpaqueReference,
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


class FakeClock:
    """Fixed test clock; no system time is read implicitly."""

    def __init__(self, value: datetime | None = None) -> None:
        self.value = value or datetime(2026, 1, 1, tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self.value


class FakeIdentityContext:
    def __init__(
        self,
        user: UserPrincipal | None = None,
        session: SessionPrincipal | None = None,
    ) -> None:
        self.user = user
        self.session = session

    def current_user(self) -> UserPrincipal:
        if self.user is None:
            raise Unauthenticated("No authenticated test principal was configured.")
        return self.user

    def current_session(self) -> SessionPrincipal:
        if self.session is None:
            raise Unauthenticated("No authenticated test session was configured.")
        return self.session


class FakeMembershipContext:
    def __init__(self) -> None:
        self._memberships: dict[str, list[MembershipSummary]] = {}
        self._contexts: dict[tuple[str, str], ActiveMembershipContext] = {}

    def add(self, membership: MembershipSummary) -> None:
        self._memberships.setdefault(membership.user_id.value, []).append(membership)
        self._contexts[(membership.user_id.value, membership.membership_id.value)] = (
            ActiveMembershipContext(
                membership_id=membership.membership_id,
                user_id=membership.user_id,
                scope=ResourceScope(membership.organization_id, membership.branch_id),
                status=membership.status,
            )
        )

    def list_for_user(self, user_id: str) -> tuple[MembershipSummary, ...]:
        return tuple(self._memberships.get(user_id, ()))

    def resolve_active(self, user_id: str, membership_id: str) -> ActiveMembershipContext:
        context = self._contexts.get((user_id, membership_id))
        if context is None:
            raise NotFoundOrOutOfScope("Membership is not visible to this User.")
        if context.status != "active":
            raise Forbidden("Membership is not active.")
        return context

    def assert_scope(
        self, context: ActiveMembershipContext, resource_scope: ResourceScope
    ) -> None:
        if context.status != "active":
            raise Forbidden("Membership is not active.")
        if context.scope != resource_scope:
            raise NotFoundOrOutOfScope("Resource scope does not exactly match the selected Membership.")


class FakeAuthorization:
    """Deterministic allow-list keyed only by the selected Membership ID."""

    def __init__(self) -> None:
        self._permissions: dict[str, frozenset[str]] | None = None
        self._delegable: dict[str, frozenset[str]] | None = None
        self._scope_grants: dict[str, frozenset[ResourceScope]] | None = None
        self._delegation_scope_grants: dict[str, frozenset[ResourceScope]] | None = None

    def configure(
        self,
        permissions: Mapping[str, frozenset[str]],
        delegable: Mapping[str, frozenset[str]] | None = None,
        scopes: Mapping[str, frozenset[ResourceScope]] | None = None,
        delegation_scopes: Mapping[str, frozenset[ResourceScope]] | None = None,
    ) -> None:
        """Keys are Membership IDs, never User IDs or role labels."""
        self._permissions = dict(permissions)
        self._delegable = dict(delegable) if delegable is not None else None
        self._scope_grants = dict(scopes) if scopes is not None else None
        self._delegation_scope_grants = (
            dict(delegation_scopes) if delegation_scopes is not None else None
        )

    @staticmethod
    def _membership_key(subject: AuthorizationSubject) -> str:
        if subject.membership.status != "active":
            raise Forbidden("Selected Membership is not active.")
        if subject.user.user_id != subject.session.user_id:
            raise Forbidden("Session does not belong to the authenticated User.")
        if subject.user.user_id != subject.membership.user_id:
            raise Forbidden("Selected Membership does not belong to the authenticated User.")
        return subject.membership.membership_id.value

    def require(
        self, subject: AuthorizationSubject, permission_key: str, scope: ResourceScope
    ) -> AuthorizationDecision:
        if self._permissions is None or self._scope_grants is None:
            raise PolicyUnavailable(
                "Permission or resource-scope policy is not configured in this test."
            )
        membership_id = self._membership_key(subject)
        allowed_permission = permission_key in self._permissions.get(
            membership_id, frozenset()
        )
        allowed_scope = (
            subject.membership.scope == scope
            and scope in self._scope_grants.get(membership_id, frozenset())
        )
        if not allowed_permission or not allowed_scope:
            raise Forbidden(
                "Permission or exact resource scope is not granted to the selected Membership."
            )
        return AuthorizationDecision(True, "TEST_MEMBERSHIP_POLICY_ALLOW")

    def can_delegate(
        self,
        grantor: AuthorizationSubject,
        permission_set: frozenset[str],
        scope: ResourceScope,
    ) -> AuthorizationDecision:
        if self._delegable is None or self._delegation_scope_grants is None:
            raise PolicyUnavailable("Delegation policy is not configured in this test.")
        membership_id = self._membership_key(grantor)
        ceiling = self._delegable.get(membership_id, frozenset())
        allowed_scope = (
            grantor.membership.scope == scope
            and scope in self._delegation_scope_grants.get(membership_id, frozenset())
        )
        if not permission_set.issubset(ceiling) or not allowed_scope:
            raise Forbidden(
                "Delegation exceeds the selected Membership permission or scope ceiling."
            )
        return AuthorizationDecision(True, "TEST_MEMBERSHIP_DELEGATION_WITHIN_CEILING")


class FakePasswordHasher:
    """Non-cryptographic in-memory test fake; never usable as a production hasher."""

    def __init__(self) -> None:
        self._sequence = 0
        self._test_passwords: dict[str, str] = {}

    def hash(self, plain_password: str) -> PasswordHash:
        if not isinstance(plain_password, str) or not plain_password:
            raise ValidationFailed("The test fake requires a non-empty password.")
        self._sequence += 1
        marker = f"TEST_ONLY_PASSWORD_HASH_{self._sequence:06d}"
        self._test_passwords[marker] = plain_password
        return PasswordHash(marker)

    def verify(self, plain_password: str, password_hash: PasswordHash) -> bool:
        return self._test_passwords.get(password_hash.value) == plain_password

    def needs_rehash(self, password_hash: PasswordHash) -> bool:
        return password_hash.value not in self._test_passwords


class FakeContactVerification:
    def __init__(self) -> None:
        self._sequence = 0
        self._records: dict[str, dict[str, object]] = {}

    def issue(self, user_id: str, channel: str, purpose: str) -> ChallengeReference:
        self._sequence += 1
        challenge_id = f"test-contact-challenge-{self._sequence:04d}"
        proof = f"TEST_ONLY_CONTACT_PROOF_{self._sequence:04d}"
        self._records[challenge_id] = {
            "user_id": user_id,
            "channel": channel,
            "purpose": purpose,
            "proof": proof,
            "consumed": False,
            "expired": False,
        }
        return ChallengeReference(_make_ref(challenge_id))

    def proof_for_test(self, challenge_reference: str) -> str:
        record = self._records.get(challenge_reference)
        if record is None:
            raise NotFoundOrOutOfScope("Test challenge does not exist.")
        return str(record["proof"])

    def expire_for_test(self, challenge_reference: str) -> None:
        record = self._records.get(challenge_reference)
        if record is None:
            raise NotFoundOrOutOfScope("Test challenge does not exist.")
        record["expired"] = True

    def verify(
        self,
        challenge_reference: str,
        proof: str,
        user_id: str,
        channel: str,
        purpose: str,
    ) -> VerificationOutcome:
        record = self._records.get(challenge_reference)
        if record is None:
            raise ChallengeInvalid("Challenge does not exist.")
        if record["expired"]:
            raise ChallengeExpired("Challenge was expired explicitly by the test.")
        if record["consumed"]:
            raise ChallengeInvalid("Challenge has already been consumed.")
        expected = (record["user_id"], record["channel"], record["purpose"])
        actual = (user_id, channel, purpose)
        if expected != actual or record["proof"] != proof:
            raise ChallengeInvalid("Challenge proof or binding did not match.")
        record["consumed"] = True
        return VerificationOutcome(verified=True)


class FakeMfaVerifier:
    def __init__(self) -> None:
        self._sequence = 0
        self._records: dict[str, dict[str, object]] = {}

    def begin(self, user_id: str, purpose: str, assurance_context: str) -> MfaChallenge:
        self._sequence += 1
        challenge_id = f"test-mfa-challenge-{self._sequence:04d}"
        proof = f"TEST_ONLY_MFA_PROOF_{self._sequence:04d}"
        self._records[challenge_id] = {
            "user_id": user_id,
            "purpose": purpose,
            "assurance_context": assurance_context,
            "proof": proof,
            "consumed": False,
        }
        return MfaChallenge(
            challenge_id=_make_ref(challenge_id),
            user_id=_make_ref(user_id),
            purpose=purpose,
        )

    def proof_for_test(self, challenge_id: str) -> str:
        record = self._records.get(challenge_id)
        if record is None:
            raise NotFoundOrOutOfScope("Test MFA challenge does not exist.")
        return str(record["proof"])

    def verify(
        self, challenge_id: str, proof: str, user_id: str, purpose: str
    ) -> MfaOutcome:
        record = self._records.get(challenge_id)
        if record is None or record["consumed"]:
            raise ChallengeInvalid("MFA challenge is invalid or already consumed.")
        if (record["user_id"], record["purpose"], record["proof"]) != (
            user_id, purpose, proof
        ):
            raise ChallengeInvalid("MFA proof or challenge binding did not match.")
        record["consumed"] = True
        return MfaOutcome(verified=True)


class FakeSessionStore:
    """Explicit in-memory test fake; never emits production credentials or cookies."""

    def __init__(self, clock: FakeClock | None = None) -> None:
        self.clock = clock or FakeClock()
        self._sequence = 0
        self._sessions: dict[str, dict[str, object]] = {}
        self._credential_to_session: dict[str, str] = {}

    def create(
        self,
        user_id: str,
        assurance_context: str,
        expires_at: datetime,
        membership_context: str | None = None,
        device_summary: str | None = None,
    ) -> IssuedSession:
        now = self.clock.now()
        if expires_at <= now:
            raise ValidationFailed("Test session expiry must be in the future.")
        self._sequence += 1
        session_id = f"test-session-{self._sequence:04d}"
        credential = SessionCredential(f"TEST_ONLY_SESSION_SECRET_{self._sequence:04d}")
        descriptor = SessionDescriptor(
            session_id=_make_ref(session_id),
            user_id=_make_ref(user_id),
            assurance_context=assurance_context,
            active_membership_id=_make_ref(membership_context) if membership_context else None,
        )
        self._sessions[session_id] = {
            "descriptor": descriptor,
            "created_at": now,
            "last_seen_at": None,
            "expires_at": expires_at,
            "device_summary": device_summary,
            "active": True,
        }
        self._credential_to_session[credential.value] = session_id
        return IssuedSession(credential=credential, descriptor=descriptor)

    def get_current(self, user_id: str, session_id: str) -> SessionDescriptor | None:
        record = self._sessions.get(session_id)
        if record is None or not record["active"] or record["expires_at"] <= self.clock.now():
            return None
        descriptor = record["descriptor"]
        if descriptor.user_id.value != user_id:
            return None
        return descriptor  # type: ignore[return-value]

    def authenticate(self, credential: SessionCredential) -> SessionDescriptor | None:
        """Test-only credential map; production uses a SHA-256 verifier in PostgreSQL."""
        session_id = self._credential_to_session.get(credential.value)
        if session_id is None:
            return None
        descriptor = self._sessions[session_id]["descriptor"]
        return self.get_current(descriptor.user_id.value, session_id)

    def compare_and_set_membership_context(
        self,
        user_id: str,
        session_id: str,
        membership_id: str | None,
        expected_context_version: int,
    ) -> SessionDescriptor:
        record = self._sessions.get(session_id)
        if record is None:
            raise NotFoundOrOutOfScope("Session is not visible.")
        descriptor = record["descriptor"]
        if descriptor.user_id.value != user_id:
            raise NotFoundOrOutOfScope("Session is not visible.")
        if not record["active"] or record["expires_at"] <= self.clock.now():
            raise Unauthenticated("Session is no longer active.")
        if descriptor.context_version != expected_context_version:
            raise Conflict("Session membership context version is stale.")
        if descriptor.active_membership_id == (
            _make_ref(membership_id) if membership_id is not None else None
        ):
            raise Conflict("Session Membership context is already selected.")
        updated = replace(
            descriptor,
            active_membership_id=_make_ref(membership_id) if membership_id else None,
            context_version=descriptor.context_version + 1,
        )
        record["descriptor"] = updated
        return updated

    def list_active(
        self, user_id: str, current_session_id: str | None = None
    ) -> tuple[SessionSummary, ...]:
        rows: list[SessionSummary] = []
        for session_id, record in self._sessions.items():
            descriptor = record["descriptor"]
            if (
                descriptor.user_id.value != user_id
                or not record["active"]
                or record["expires_at"] <= self.clock.now()
            ):
                continue
            rows.append(
                SessionSummary(
                    session_id=descriptor.session_id,
                    user_id=descriptor.user_id,
                    is_current=current_session_id == session_id,
                    created_at=record["created_at"],  # type: ignore[arg-type]
                    last_seen_at=record["last_seen_at"],  # type: ignore[arg-type]
                    device_summary=record["device_summary"],  # type: ignore[arg-type]
                )
            )
        return tuple(rows)

    def revoke(self, user_id: str, session_id: str) -> ConsumeOutcome:
        record = self._sessions.get(session_id)
        if record is None:
            return ConsumeOutcome(consumed=False)
        descriptor = record["descriptor"]
        if descriptor.user_id.value != user_id or not record["active"]:
            return ConsumeOutcome(consumed=False)
        record["active"] = False
        return ConsumeOutcome(consumed=True)

    def revoke_all(self, user_id: str, except_session_id: str | None = None) -> int:
        changed = 0
        for session_id, record in self._sessions.items():
            descriptor = record["descriptor"]
            if (
                descriptor.user_id.value == user_id
                and record["active"]
                and session_id != except_session_id
            ):
                record["active"] = False
                changed += 1
        return changed


class FakeInvitationTokens:
    def __init__(self) -> None:
        self._sequence = 0
        self._records: dict[str, dict[str, object]] = {}
        self._validated_for_test: set[str] = set()

    def issue(self, invitation_context: Mapping[str, str]) -> InvitationReference:
        self._sequence += 1
        invitation_id = f"test-invitation-{self._sequence:04d}"
        secret = f"TEST_ONLY_INVITATION_SECRET_{self._sequence:04d}"
        self._records[secret] = {
            "invitation_id": invitation_id,
            "context": dict(invitation_context),
            "consumed": False,
            "revoked": False,
            "expired": False,
        }
        return InvitationReference(_make_ref(invitation_id), secret)

    def validate(
        self, reference: str, invitee_binding: Mapping[str, str]
    ) -> InvitationValidation:
        record = self._records.get(reference)
        if record is None:
            return InvitationValidation(False, "INVALID")
        if record["expired"]:
            return InvitationValidation(False, "EXPIRED")
        if record["revoked"]:
            return InvitationValidation(False, "REVOKED")
        if record["consumed"]:
            return InvitationValidation(False, "CONSUMED")
        context = record["context"]
        if any(context.get(key) != value for key, value in invitee_binding.items()):
            self._validated_for_test.discard(reference)
            return InvitationValidation(False, "BINDING_MISMATCH")
        self._validated_for_test.add(reference)
        return InvitationValidation(True, "VALID")

    def consume(self, reference: str, user_id: str) -> ConsumeOutcome:
        if reference not in self._validated_for_test:
            raise ChallengeInvalid("Invitation must be validated for the invitee before consume.")
        validation = self.validate(reference, {})
        if not validation.valid:
            raise Conflict("Invitation cannot be consumed in its current state.")
        self._validated_for_test.discard(reference)
        self._records[reference]["consumed"] = True
        self._records[reference]["accepted_by"] = user_id
        return ConsumeOutcome(consumed=True)

    def revoke(self, invitation_id: str, actor: UserPrincipal) -> None:
        for record in self._records.values():
            if record["invitation_id"] == invitation_id:
                if record["consumed"]:
                    raise Conflict("A consumed invitation cannot be revoked in this fake.")
                record["revoked"] = True
                record["revoked_by"] = actor.user_id.value
                return
        raise NotFoundOrOutOfScope("Invitation is not visible.")

    def expire_for_test(self, secret: str) -> None:
        record = self._records.get(secret)
        if record is None:
            raise NotFoundOrOutOfScope("Test invitation does not exist.")
        record["expired"] = True


class FakeRegistrationReview:
    """State fake only; authorization must be supplied by a separate port."""

    def __init__(self) -> None:
        self._sequence = 0
        self._requests: dict[str, StudentRegistrationRequest] = {}
        self.decisions: list[RegistrationDecision] = []

    def submit(self, request: RegistrationSubmission) -> StudentRegistrationRequest:
        self._sequence += 1
        request = StudentRegistrationRequest(
            request_id=_make_ref(f"test-registration-{self._sequence:04d}"),
            user_id=request.user_id,
            organization_id=request.organization_id,
            status="pending",
        )
        self._requests[request.request_id.value] = request
        return request

    def get_pending(
        self, request_id: str, scope: ResourceScope
    ) -> StudentRegistrationRequest:
        request = self._requests.get(request_id)
        if request is None or request.organization_id != scope.organization_id:
            raise NotFoundOrOutOfScope("Registration request is not visible.")
        if request.status != "pending":
            raise Conflict("Registration request is no longer pending.")
        return request

    def decide(
        self, request_id: str, reviewer: UserPrincipal, decision: str, reason: str
    ) -> RegistrationDecision:
        request = self._requests.get(request_id)
        if request is None:
            raise NotFoundOrOutOfScope("Registration request is not visible.")
        if request.status != "pending":
            raise Conflict("Registration request already has a decision.")
        normalized = decision.lower()
        if normalized not in {"approve", "reject"}:
            raise ValidationFailed("Decision must be approve or reject.")
        if normalized == "reject" and not reason.strip():
            raise ValidationFailed("A rejection reason is required.")
        status = "approved" if normalized == "approve" else "rejected"
        self._requests[request_id] = replace(request, status=status)
        result = RegistrationDecision(
            request_id=request.request_id,
            reviewer_id=reviewer.user_id,
            decision=normalized,
            status=status,
        )
        self.decisions.append(result)
        return result


class FakeAuditWriter:
    """Captures safe test events and rejects metadata keys that could hold secrets."""

    _forbidden_fragments = (
        "password", "hash", "otp", "proof", "secret", "cookie",
        "csrf", "token", "biometric", "embedding", "face",
    )

    def __init__(self) -> None:
        self.events: list[AuditEvent] = []
        self.fail_on_append = False

    def append(self, event: AuditEvent) -> None:
        if self.fail_on_append:
            raise RuntimeError("Simulated audit dependency failure.")
        forbidden = [
            key for key in event.metadata
            if any(fragment in key.lower() for fragment in self._forbidden_fragments)
        ]
        if forbidden:
            raise ValidationFailed(
                "Sensitive metadata keys are forbidden in audit events: "
                + ", ".join(sorted(forbidden))
            )
        self.events.append(event)


class FakeRateLimitPolicy:
    """No default allow: each tested subject/operation must be explicitly configured."""

    def __init__(self) -> None:
        self._decisions: dict[tuple[str, str], RateLimitDecision] = {}
        self.failures: list[tuple[str, str, dict[str, str]]] = []

    def configure(
        self, subject: str, operation: str, decision: RateLimitDecision
    ) -> None:
        self._decisions[(subject, operation)] = decision

    def check(
        self, subject: str, operation: str, context: Mapping[str, str]
    ) -> RateLimitDecision:
        decision = self._decisions.get((subject, operation))
        if decision is None:
            raise PolicyUnavailable("Rate-limit policy is not configured in this test.")
        if not decision.allowed:
            raise RateLimited("Configured test rate limit denied the operation.")
        return decision

    def record_failure(
        self, subject: str, operation: str, context: Mapping[str, str]
    ) -> None:
        self.failures.append((subject, operation, dict(context)))


class FakeUnitOfWork:
    """Transactional dictionary fake; not a substitute for database concurrency tests."""

    def __init__(self, state: dict[str, object] | None = None) -> None:
        self.state = state if state is not None else {}
        self._snapshot: dict[str, object] | None = None
        self._committed = False
        self._entered = False
        self._tenant_subject: AuthorizationSubject | None = None

    def __enter__(self) -> FakeUnitOfWork:
        if self._entered:
            raise RuntimeError("FakeUnitOfWork instance cannot be re-entered.")
        self._entered = True
        self._snapshot = deepcopy(self.state)
        return self

    def bind_tenant_context(self, subject: AuthorizationSubject) -> None:
        if not self._entered:
            raise RuntimeError("Tenant context can only be bound inside an active Unit of Work.")
        if self._tenant_subject is not None:
            raise Conflict("Tenant context is immutable once bound to a Unit of Work.")
        if subject.membership.status != "active":
            raise Forbidden("Only an active selected Membership can bind tenant context.")
        self._tenant_subject = subject

    @property
    def bound_subject(self) -> AuthorizationSubject | None:
        return self._tenant_subject

    @property
    def tenant_context(self) -> AuthorizationSubject | None:
        return self._tenant_subject

    def commit(self) -> None:
        if not self._entered:
            raise RuntimeError("Unit of Work has not been entered.")
        self._committed = True

    def rollback(self) -> None:
        if not self._entered or self._snapshot is None:
            raise RuntimeError("Unit of Work has not been entered.")
        self.state.clear()
        self.state.update(deepcopy(self._snapshot))
        self._committed = False

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            if exc_type is not None or not self._committed:
                self.rollback()
        finally:
            self._tenant_subject = None
        return False


class FakeCsrfPolicy:
    """Explicit token/origin equality fake for tests; not a CSRF implementation."""

    def __init__(self) -> None:
        self._bindings: dict[str, tuple[str, str]] | None = None

    def configure(self, session_reference: str, token: str, origin: str) -> None:
        if self._bindings is None:
            self._bindings = {}
        self._bindings[session_reference] = (token, origin)

    def validate(
        self, session_reference: str, submitted_token: str, origin: str
    ) -> None:
        if self._bindings is None:
            raise PolicyUnavailable("CSRF policy is not configured in this test.")
        expected = self._bindings.get(session_reference)
        if expected is None:
            raise PolicyUnavailable("No CSRF test policy is bound to this session.")
        if expected != (submitted_token, origin):
            raise Forbidden("CSRF test token or origin did not match.")


def _make_ref(value: str) -> OpaqueReference:
    return OpaqueReference(value)
