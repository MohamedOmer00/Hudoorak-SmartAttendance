from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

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
from backend.modules.identity.domain.value_objects import (
    ActiveMembershipContext,
    AuditEvent,
    AuthorizationSubject,
    MembershipSummary,
    OpaqueReference,
    RateLimitDecision,
    RegistrationSubmission,
    ResourceScope,
    ScopeKind,
    SessionCredential,
    SessionDescriptor,
    SessionPrincipal,
    UserPrincipal,
)
from backend.modules.identity.ports.contracts import (
    AuditWriterPort,
    AuthorizationPort,
    ContactVerificationPort,
    CsrfPolicyPort,
    IdentityContextPort,
    InvitationTokenPort,
    MfaVerifierPort,
    MembershipContextPort,
    PasswordHasherPort,
    RateLimitPolicyPort,
    RegistrationReviewPort,
    SessionAuthenticatorPort,
    SessionStorePort,
    UnitOfWorkPort,
)
from tests.identity.support.fakes import (
    FakeAuditWriter,
    FakeAuthorization,
    FakeContactVerification,
    FakeCsrfPolicy,
    FakeIdentityContext,
    FakeInvitationTokens,
    FakeMembershipContext,
    FakeMfaVerifier,
    FakePasswordHasher,
    FakeRateLimitPolicy,
    FakeRegistrationReview,
    FakeSessionStore,
    FakeUnitOfWork,
)


def ref(value: str) -> OpaqueReference:
    return OpaqueReference(value)


def authorization_subject(
    user_id: str = "user-001",
    membership_id: str = "membership-001",
    scope: ResourceScope | None = None,
) -> AuthorizationSubject:
    user = UserPrincipal(ref(user_id), "test-assurance")
    session = SessionPrincipal(
        ref("session-001"), ref(user_id), ref(membership_id)
    )
    membership = ActiveMembershipContext(
        ref(membership_id),
        ref(user_id),
        scope or ResourceScope.organization(ref("org-001")),
        "active",
    )
    return AuthorizationSubject(user=user, session=session, membership=membership)


class OpaqueReferenceTests(unittest.TestCase):
    def test_session_credential_is_hidden_from_repr(self) -> None:
        credential = SessionCredential("high-entropy-test-secret")
        self.assertNotIn("high-entropy-test-secret", repr(credential))

    def test_empty_session_credential_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            SessionCredential("")

    def test_identifier_remains_opaque_and_does_not_assume_uuid_or_integer(self) -> None:
        self.assertEqual(ref("STU-00017").value, "STU-00017")
        self.assertEqual(ref("user_external/ref:7").value, "user_external/ref:7")

    def test_empty_reference_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ref("")

    def test_whitespace_only_reference_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ref("   ")

    def test_reference_is_not_silently_trimmed(self) -> None:
        with self.assertRaises(ValueError):
            ref(" user-001 ")


class IdentityAndMembershipFakeTests(unittest.TestCase):
    def test_identity_context_fails_closed_when_user_missing(self) -> None:
        with self.assertRaises(Unauthenticated):
            FakeIdentityContext().current_user()

    def test_identity_context_returns_explicit_test_principal(self) -> None:
        principal = UserPrincipal(ref("user-001"), "test-assurance")
        self.assertEqual(FakeIdentityContext(user=principal).current_user(), principal)

    def test_membership_list_is_scoped_to_owning_user(self) -> None:
        fake = FakeMembershipContext()
        fake.add(MembershipSummary(
            ref("membership-001"), ref("user-001"), ref("org-001"),
            ref("branch-001"), "active", ("Display only",),
        ))
        self.assertEqual(len(fake.list_for_user("user-001")), 1)
        self.assertEqual(fake.list_for_user("user-002"), ())

    def test_membership_resolution_rejects_another_users_membership(self) -> None:
        fake = FakeMembershipContext()
        fake.add(MembershipSummary(
            ref("membership-001"), ref("user-001"), ref("org-001"),
            ref("branch-001"), "active",
        ))
        with self.assertRaises(NotFoundOrOutOfScope):
            fake.resolve_active("user-002", "membership-001")

    def test_inactive_membership_cannot_be_resolved_as_active(self) -> None:
        fake = FakeMembershipContext()
        fake.add(MembershipSummary(
            ref("membership-001"), ref("user-001"), ref("org-001"),
            ref("branch-001"), "suspended",
        ))
        with self.assertRaises(Forbidden):
            fake.resolve_active("user-001", "membership-001")

    def test_membership_scope_rejects_cross_organization_or_branch(self) -> None:
        fake = FakeMembershipContext()
        fake.add(MembershipSummary(
            ref("membership-001"), ref("user-001"), ref("org-001"),
            ref("branch-001"), "active",
        ))
        context = fake.resolve_active("user-001", "membership-001")
        with self.assertRaises(NotFoundOrOutOfScope):
            fake.assert_scope(context, ResourceScope.branch(ref("org-002"), ref("branch-001")))
        with self.assertRaises(NotFoundOrOutOfScope):
            fake.assert_scope(context, ResourceScope.branch(ref("org-001"), ref("branch-002")))
        with self.assertRaises(NotFoundOrOutOfScope):
            fake.assert_scope(context, ResourceScope.organization(ref("org-001")))

    def test_organization_membership_does_not_implicitly_cover_branch(self) -> None:
        fake = FakeMembershipContext()
        fake.add(MembershipSummary(
            ref("membership-org"), ref("user-001"), ref("org-001"), None, "active"
        ))
        context = fake.resolve_active("user-001", "membership-org")
        with self.assertRaises(NotFoundOrOutOfScope):
            fake.assert_scope(context, ResourceScope.branch(ref("org-001"), ref("branch-001")))


class SecurityBoundaryFakeTests(unittest.TestCase):
    def test_authorization_fails_closed_when_policy_is_not_configured(self) -> None:
        fake = FakeAuthorization()
        with self.assertRaises(PolicyUnavailable):
            fake.require(
                authorization_subject(),
                "attendance.devices.manage",
                ResourceScope.organization(ref("org-001")),
            )

    def test_unknown_permission_is_denied_under_explicit_membership_policy(self) -> None:
        fake = FakeAuthorization()
        fake.configure(
            {"membership-001": frozenset({"profile.read"})},
            scopes={
                "membership-001": frozenset({ResourceScope.organization(ref("org-001"))})
            },
        )
        with self.assertRaises(Forbidden):
            fake.require(
                authorization_subject(),
                "unregistered.permission",
                ResourceScope.organization(ref("org-001")),
            )

    def test_authorization_grant_is_bound_to_selected_membership_and_exact_scope(self) -> None:
        branch_scope = ResourceScope.branch(ref("org-001"), ref("branch-001"))
        fake = FakeAuthorization()
        fake.configure(
            {"membership-001": frozenset({"profile.read"})},
            scopes={"membership-001": frozenset({branch_scope})},
        )
        subject = authorization_subject(scope=branch_scope)
        fake.require(subject, "profile.read", branch_scope)
        with self.assertRaises(Forbidden):
            fake.require(
                subject, "profile.read",
                ResourceScope.branch(ref("org-002"), ref("branch-001")),
            )
        with self.assertRaises(Forbidden):
            fake.require(
                subject, "profile.read",
                ResourceScope.organization(ref("org-001")),
            )

    def test_permissions_from_an_unselected_membership_are_never_unioned(self) -> None:
        branch_a1 = ResourceScope.branch(ref("org-001"), ref("branch-001"))
        branch_a2 = ResourceScope.branch(ref("org-001"), ref("branch-002"))
        fake = FakeAuthorization()
        fake.configure(
            {
                "membership-a1": frozenset({"attendance.read"}),
                "membership-a2": frozenset({"attendance.export"}),
            },
            scopes={
                "membership-a1": frozenset({branch_a1}),
                "membership-a2": frozenset({branch_a2}),
            },
        )
        selected_a1 = authorization_subject(
            membership_id="membership-a1", scope=branch_a1
        )
        fake.require(selected_a1, "attendance.read", branch_a1)
        with self.assertRaises(Forbidden):
            fake.require(selected_a1, "attendance.export", branch_a1)

    def test_authorization_subject_rejects_user_session_or_membership_mismatch(self) -> None:
        user = UserPrincipal(ref("user-001"), "test")
        wrong_session = SessionPrincipal(
            ref("session-001"), ref("user-002"), ref("membership-001")
        )
        membership = ActiveMembershipContext(
            ref("membership-001"), ref("user-001"),
            ResourceScope.organization(ref("org-001")), "active"
        )
        with self.assertRaises(ValueError):
            AuthorizationSubject(user, wrong_session, membership)

    def test_authorization_subject_requires_membership_selected_by_session(self) -> None:
        user = UserPrincipal(ref("user-001"), "test")
        session = SessionPrincipal(
            ref("session-001"), ref("user-001"), ref("membership-a")
        )
        membership = ActiveMembershipContext(
            ref("membership-b"), ref("user-001"),
            ResourceScope.organization(ref("org-001")), "active"
        )
        with self.assertRaises(ValueError):
            AuthorizationSubject(user, session, membership)

    def test_session_principal_defaults_to_context_version_one(self) -> None:
        session = SessionPrincipal(
            ref("session-001"), ref("user-001"), ref("membership-001")
        )
        self.assertEqual(session.context_version, 1)

    def test_session_principal_rejects_zero_or_negative_context_version(self) -> None:
        for version in (0, -1):
            with self.subTest(version=version):
                with self.assertRaises(ValueError):
                    SessionPrincipal(
                        ref("session-001"), ref("user-001"), ref("membership-001"),
                        context_version=version
                    )

    def test_session_descriptor_defaults_to_context_version_one(self) -> None:
        descriptor = SessionDescriptor(
            ref("session-001"), ref("user-001"), "test-assurance"
        )
        self.assertEqual(descriptor.context_version, 1)

    def test_session_descriptor_rejects_zero_context_version(self) -> None:
        with self.assertRaises(ValueError):
            SessionDescriptor(
                ref("session-001"), ref("user-001"), "test-assurance",
                context_version=0
            )

    def test_delegation_fails_closed_when_delegation_policy_is_not_configured(self) -> None:
        fake = FakeAuthorization()
        with self.assertRaises(PolicyUnavailable):
            fake.can_delegate(
                authorization_subject(),
                frozenset({"profile.read"}),
                ResourceScope.organization(ref("org-001")),
            )

    def test_delegation_cannot_exceed_selected_membership_ceiling(self) -> None:
        branch_scope = ResourceScope.branch(ref("org-001"), ref("branch-001"))
        fake = FakeAuthorization()
        fake.configure(
            {"membership-001": frozenset({"profile.read", "profile.update"})},
            {"membership-001": frozenset({"profile.read"})},
            scopes={"membership-001": frozenset({branch_scope})},
            delegation_scopes={"membership-001": frozenset({branch_scope})},
        )
        with self.assertRaises(Forbidden):
            fake.can_delegate(
                authorization_subject(scope=branch_scope),
                frozenset({"profile.read", "attendance.devices.manage"}),
                branch_scope,
            )

    def test_platform_scope_is_explicit_and_cannot_carry_tenant_ids(self) -> None:
        self.assertEqual(ResourceScope.platform().kind, ScopeKind.PLATFORM)
        with self.assertRaises(ValueError):
            ResourceScope(kind=ScopeKind.PLATFORM, organization_id=ref("org-001"))
        with self.assertRaises(ValueError):
            ResourceScope()

    def test_password_fake_is_explicitly_test_only_and_never_verifies_wrong_value(self) -> None:
        fake = FakePasswordHasher()
        encoded = fake.hash("synthetic-password")
        self.assertTrue(encoded.value.startswith("TEST_ONLY_"))
        self.assertTrue(fake.verify("synthetic-password", encoded))
        self.assertFalse(fake.verify("different-password", encoded))
        self.assertFalse(fake.needs_rehash(encoded))
        self.assertTrue(fake.needs_rehash(type(encoded)("not-issued-by-this-fake")))

    def test_contact_challenge_is_bound_to_user_channel_and_purpose(self) -> None:
        fake = FakeContactVerification()
        challenge = fake.issue("user-001", "phone", "student-onboarding")
        proof = fake.proof_for_test(challenge.challenge_id.value)
        with self.assertRaises(ChallengeInvalid):
            fake.verify(
                challenge.challenge_id.value, proof, "user-002", "phone", "student-onboarding"
            )
        result = fake.verify(
            challenge.challenge_id.value, proof, "user-001", "phone", "student-onboarding"
        )
        self.assertTrue(result.verified)

    def test_contact_challenge_is_one_time_and_expiry_is_explicit_in_test(self) -> None:
        fake = FakeContactVerification()
        challenge = fake.issue("user-001", "email", "contact-change")
        proof = fake.proof_for_test(challenge.challenge_id.value)
        fake.verify(challenge.challenge_id.value, proof, "user-001", "email", "contact-change")
        with self.assertRaises(ChallengeInvalid):
            fake.verify(challenge.challenge_id.value, proof, "user-001", "email", "contact-change")

        expired = fake.issue("user-001", "email", "recovery")
        expired_proof = fake.proof_for_test(expired.challenge_id.value)
        fake.expire_for_test(expired.challenge_id.value)
        with self.assertRaises(ChallengeExpired):
            fake.verify(expired.challenge_id.value, expired_proof, "user-001", "email", "recovery")

    def test_mfa_challenge_is_bound_and_single_use(self) -> None:
        fake = FakeMfaVerifier()
        challenge = fake.begin("user-001", "authentication", "test")
        proof = fake.proof_for_test(challenge.challenge_id.value)
        with self.assertRaises(ChallengeInvalid):
            fake.verify(challenge.challenge_id.value, proof, "user-002", "authentication")
        result = fake.verify(challenge.challenge_id.value, proof, "user-001", "authentication")
        self.assertTrue(result.verified)
        with self.assertRaises(ChallengeInvalid):
            fake.verify(challenge.challenge_id.value, proof, "user-001", "authentication")

    def test_session_listing_and_revocation_are_owner_scoped(self) -> None:
        fake = FakeSessionStore()
        expires_at = fake.clock.now() + timedelta(hours=1)
        own = fake.create("user-001", "test", expires_at)
        other = fake.create("user-002", "test", expires_at)
        self.assertEqual(
            len(fake.list_active("user-001", own.descriptor.session_id.value)), 1
        )
        self.assertFalse(
            fake.revoke("user-001", other.descriptor.session_id.value).consumed
        )
        self.assertIsNotNone(
            fake.get_current("user-001", own.descriptor.session_id.value)
        )
        self.assertTrue(
            fake.revoke("user-001", own.descriptor.session_id.value).consumed
        )
        self.assertIsNone(
            fake.get_current("user-001", own.descriptor.session_id.value)
        )

    def test_session_issue_returns_secret_once_and_authentication_uses_it(self) -> None:
        fake = FakeSessionStore()
        issued = fake.create(
            "user-001", "test",
            fake.clock.now() + timedelta(hours=1),
        )
        self.assertNotIn(issued.credential.value, repr(issued))
        self.assertEqual(
            fake.authenticate(issued.credential),
            issued.descriptor,
        )
        self.assertIsNone(fake.authenticate(SessionCredential("not-issued")))

    def test_session_membership_context_uses_compare_and_set_version(self) -> None:
        fake = FakeSessionStore()
        issued = fake.create(
            "user-001", "test",
            fake.clock.now() + timedelta(hours=1),
        )
        session = issued.descriptor
        selected = fake.compare_and_set_membership_context(
            "user-001", session.session_id.value, "membership-001", 1
        )
        self.assertEqual(selected.active_membership_id, ref("membership-001"))
        self.assertEqual(selected.context_version, 2)
        with self.assertRaises(Conflict):
            fake.compare_and_set_membership_context(
                "user-001", session.session_id.value, "membership-002", 1
            )
        unchanged = fake.get_current("user-001", session.session_id.value)
        self.assertEqual(unchanged.active_membership_id, ref("membership-001"))
        self.assertEqual(unchanged.context_version, 2)

    def test_session_membership_context_update_is_owner_scoped(self) -> None:
        fake = FakeSessionStore()
        issued = fake.create(
            "user-001", "test",
            fake.clock.now() + timedelta(hours=1),
        )
        session = issued.descriptor
        with self.assertRaises(NotFoundOrOutOfScope):
            fake.compare_and_set_membership_context(
                "user-002", session.session_id.value, "membership-002", 1
            )
        self.assertEqual(
            fake.get_current("user-001", session.session_id.value).context_version, 1
        )

    def test_session_revoke_all_can_preserve_explicit_current_session(self) -> None:
        fake = FakeSessionStore()
        expires_at = fake.clock.now() + timedelta(hours=1)
        first = fake.create("user-001", "test", expires_at).descriptor
        second = fake.create("user-001", "test", expires_at).descriptor
        self.assertEqual(
            fake.revoke_all("user-001", except_session_id=second.session_id.value), 1
        )
        self.assertIsNone(fake.get_current("user-001", first.session_id.value))
        self.assertIsNotNone(fake.get_current("user-001", second.session_id.value))

    def test_invitation_is_single_use_and_bound_to_invitee(self) -> None:
        fake = FakeInvitationTokens()
        issued = fake.issue({"email": "person@example.test", "scope": "branch-01"})
        mismatch = fake.validate(issued.secret, {"email": "other@example.test"})
        self.assertFalse(mismatch.valid)
        valid = fake.validate(issued.secret, {"email": "person@example.test"})
        self.assertTrue(valid.valid)
        fake.consume(issued.secret, "user-001")
        self.assertEqual(
            fake.validate(issued.secret, {"email": "person@example.test"}).reason_code,
            "CONSUMED",
        )

    def test_invitation_cannot_be_consumed_before_invitee_validation(self) -> None:
        fake = FakeInvitationTokens()
        issued = fake.issue({"email": "person@example.test"})
        with self.assertRaises(ChallengeInvalid):
            fake.consume(issued.secret, "user-001")

    def test_invitation_expiry_and_revocation_are_explicit_test_states(self) -> None:
        fake = FakeInvitationTokens()
        issued = fake.issue({"email": "person@example.test"})
        fake.expire_for_test(issued.secret)
        self.assertEqual(fake.validate(issued.secret, {}).reason_code, "EXPIRED")
        another = fake.issue({"email": "person@example.test"})
        fake.revoke(another.invitation_id.value, UserPrincipal(ref("admin-001"), "test"))
        self.assertEqual(fake.validate(another.secret, {}).reason_code, "REVOKED")

    def test_registration_is_pending_until_explicit_decision(self) -> None:
        fake = FakeRegistrationReview()
        request = fake.submit(RegistrationSubmission(ref("user-001"), ref("org-001")))
        pending = fake.get_pending(
            request.request_id.value, ResourceScope(ref("org-001"))
        )
        self.assertEqual(pending.status, "pending")
        with self.assertRaises(NotFoundOrOutOfScope):
            fake.get_pending(request.request_id.value, ResourceScope(ref("org-002")))

    def test_registration_rejection_requires_reason_and_is_not_repeatable(self) -> None:
        fake = FakeRegistrationReview()
        request = fake.submit(RegistrationSubmission(ref("user-001"), ref("org-001")))
        with self.assertRaises(ValidationFailed):
            fake.decide(request.request_id.value, UserPrincipal(ref("reviewer-1"), "test"), "reject", "  ")
        result = fake.decide(request.request_id.value, UserPrincipal(ref("reviewer-1"), "test"), "reject", "Not eligible")
        self.assertEqual(result.status, "rejected")
        with self.assertRaises(Conflict):
            fake.decide(request.request_id.value, UserPrincipal(ref("reviewer-1"), "test"), "approve", "later")

    def test_audit_fake_rejects_sensitive_metadata_keys(self) -> None:
        fake = FakeAuditWriter()
        event = AuditEvent(
            action="profile.updated",
            actor_id=ref("user-001"),
            resource_type="user",
            resource_id=ref("user-001"),
            occurred_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            metadata={"password": "must-not-be-recorded"},
        )
        with self.assertRaises(ValidationFailed):
            fake.append(event)
        self.assertEqual(fake.events, [])

    def test_audit_fake_accepts_safe_metadata(self) -> None:
        fake = FakeAuditWriter()
        event = AuditEvent(
            action="membership.reviewed",
            actor_id=ref("reviewer-001"),
            resource_type="registration",
            resource_id=ref("registration-001"),
            occurred_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            metadata={"decision": "rejected", "reason_code": "ineligible"},
        )
        fake.append(event)
        self.assertEqual(len(fake.events), 1)

    def test_rate_limit_policy_fails_closed_when_not_configured(self) -> None:
        fake = FakeRateLimitPolicy()
        with self.assertRaises(PolicyUnavailable):
            fake.check("user-001", "sign-in", {})

    def test_rate_limit_policy_uses_only_explicit_test_decisions(self) -> None:
        fake = FakeRateLimitPolicy()
        fake.configure("user-001", "sign-in", RateLimitDecision(allowed=False, retry_after_seconds=10))
        with self.assertRaises(RateLimited):
            fake.check("user-001", "sign-in", {})
        fake.configure("user-002", "sign-in", RateLimitDecision(allowed=True))
        self.assertTrue(fake.check("user-002", "sign-in", {}).allowed)
        fake.record_failure("user-002", "sign-in", {"source": "test"})
        self.assertEqual(len(fake.failures), 1)

    def test_unit_of_work_rolls_back_uncommitted_state(self) -> None:
        state: dict[str, object] = {"existing": 1}
        with FakeUnitOfWork(state) as uow:
            uow.state["new"] = 2
        self.assertEqual(state, {"existing": 1})

    def test_unit_of_work_rolls_back_on_exception(self) -> None:
        state: dict[str, object] = {"existing": 1}
        with self.assertRaises(RuntimeError):
            with FakeUnitOfWork(state) as uow:
                uow.state["new"] = 2
                raise RuntimeError("synthetic failure")
        self.assertEqual(state, {"existing": 1})

    def test_unit_of_work_requires_active_scope_before_binding_tenant_context(self) -> None:
        uow = FakeUnitOfWork()
        with self.assertRaises(RuntimeError):
            uow.bind_tenant_context(authorization_subject())

    def test_unit_of_work_binds_one_immutable_membership_context(self) -> None:
        scope_a = ResourceScope.branch(ref("org-001"), ref("branch-001"))
        scope_b = ResourceScope.branch(ref("org-002"), ref("branch-002"))
        subject_a = authorization_subject(scope=scope_a)
        subject_b = authorization_subject(
            membership_id="membership-002", scope=scope_b
        )
        with FakeUnitOfWork() as uow:
            uow.bind_tenant_context(subject_a)
            with self.assertRaises(Conflict):
                uow.bind_tenant_context(subject_b)

    def test_unit_of_work_clears_tenant_context_after_transaction_exit(self) -> None:
        uow = FakeUnitOfWork()
        subject = authorization_subject()
        with uow:
            uow.bind_tenant_context(subject)
            self.assertEqual(uow.tenant_context, subject)
        self.assertIsNone(uow.tenant_context)

    def test_unit_of_work_commit_preserves_state(self) -> None:
        state: dict[str, object] = {}
        with FakeUnitOfWork(state) as uow:
            uow.state["committed"] = True
            uow.commit()
        self.assertEqual(state, {"committed": True})

    def test_csrf_policy_fails_closed_when_unconfigured_and_rejects_mismatch(self) -> None:
        fake = FakeCsrfPolicy()
        with self.assertRaises(PolicyUnavailable):
            fake.validate("session-001", "token", "https://app.example.test")
        fake.configure("session-001", "test-token", "https://app.example.test")
        fake.validate("session-001", "test-token", "https://app.example.test")
        with self.assertRaises(Forbidden):
            fake.validate("session-001", "wrong-token", "https://app.example.test")
        with self.assertRaises(Forbidden):
            fake.validate("session-001", "test-token", "https://evil.example.test")


class PortShapeTests(unittest.TestCase):
    def test_test_fakes_structurally_implement_all_fourteen_ports(self) -> None:
        fixtures = [
            (FakeIdentityContext(), IdentityContextPort),
            (FakeMembershipContext(), MembershipContextPort),
            (FakeAuthorization(), AuthorizationPort),
            (FakePasswordHasher(), PasswordHasherPort),
            (FakeContactVerification(), ContactVerificationPort),
            (FakeMfaVerifier(), MfaVerifierPort),
            (FakeSessionStore(), SessionStorePort),
            (FakeSessionStore(), SessionAuthenticatorPort),
            (FakeInvitationTokens(), InvitationTokenPort),
            (FakeRegistrationReview(), RegistrationReviewPort),
            (FakeAuditWriter(), AuditWriterPort),
            (FakeRateLimitPolicy(), RateLimitPolicyPort),
            (FakeUnitOfWork(), UnitOfWorkPort),
            (FakeCsrfPolicy(), CsrfPolicyPort),
        ]
        for fake, protocol in fixtures:
            with self.subTest(port=protocol.__name__):
                self.assertIsInstance(fake, protocol)


if __name__ == "__main__":
    unittest.main()
