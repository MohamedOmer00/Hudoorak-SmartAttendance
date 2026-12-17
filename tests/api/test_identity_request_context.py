"""FastAPI boundary tests for server-derived Membership context.

The test-only header extractor is not a production authentication scheme. It proves
that the request dependency delegates its opaque credential to a server-side session
authenticator and ignores client-supplied tenant identity headers.
"""
from __future__ import annotations

import unittest
from dataclasses import dataclass

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from backend.modules.identity.api.dependencies import (
    IdentityRequestRuntime,
    get_authenticated_session_request,
    get_authorization_subject,
    get_identity_unit_of_work,
)
from backend.modules.identity.domain.errors import Forbidden, NotFoundOrOutOfScope
from backend.modules.identity.domain.value_objects import (
    ActiveMembershipContext,
    AuthorizationSubject,
    OpaqueReference,
    ResourceScope,
    SessionCredential,
    SessionDescriptor,
)


def ref(value: str) -> OpaqueReference:
    return OpaqueReference(value)


@dataclass
class TestCredentialExtractor:
    """Test-only credential reader; never use as the deployed credential policy."""

    header_name: str = "x-test-session"

    def extract(self, request):
        value = request.headers.get(self.header_name)
        return SessionCredential(value) if value else None


class TestSessionAuthenticator:
    def __init__(self, sessions: dict[str, SessionDescriptor] | None = None):
        self.sessions = sessions or {}
        self.seen_credentials: list[str] = []

    def authenticate(self, credential: SessionCredential) -> SessionDescriptor | None:
        self.seen_credentials.append(credential.value)
        return self.sessions.get(credential.value)


class TestMembershipContext:
    def __init__(
        self,
        contexts: dict[tuple[str, str], ActiveMembershipContext] | None = None,
    ):
        self.contexts = contexts or {}
        self.calls: list[tuple[str, str]] = []

    def list_for_user(self, user_id: str):
        return ()

    def resolve_active(self, user_id: str, membership_id: str) -> ActiveMembershipContext:
        self.calls.append((user_id, membership_id))
        context = self.contexts.get((user_id, membership_id))
        if context is None:
            raise NotFoundOrOutOfScope(
                "Membership is not owned by this User or is not visible."
            )
        if context.status != "active":
            raise Forbidden("Membership is not active.")
        return context

    def assert_scope(self, context: ActiveMembershipContext, resource_scope: ResourceScope):
        if context.scope != resource_scope:
            raise NotFoundOrOutOfScope("The scope does not match.")


class TestUnitOfWork:
    def __init__(self):
        self.bound_subject: AuthorizationSubject | None = None
        self.entered = False
        self.exited = False

    def __enter__(self):
        if self.entered:
            raise RuntimeError("UnitOfWork already entered.")
        self.entered = True
        return self

    def bind_tenant_context(self, subject: AuthorizationSubject) -> None:
        if not self.entered or self.bound_subject is not None:
            raise RuntimeError("UnitOfWork must be active and receive one immutable subject.")
        self.bound_subject = subject

    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass

    def __exit__(self, exc_type, exc_value, traceback):
        self.exited = True
        return False


class TestUnitOfWorkFactory:
    def __init__(self):
        self.created: list[TestUnitOfWork] = []

    def __call__(self):
        unit = TestUnitOfWork()
        self.created.append(unit)
        return unit


class TestRequestPortsFactory:
    def __init__(self, authenticator, memberships):
        self.authenticator = authenticator
        self.memberships = memberships
        self.created_for: list[TestUnitOfWork] = []

    def for_unit_of_work(self, unit_of_work):
        if not unit_of_work.entered:
            raise AssertionError("Identity bootstrap reads must run inside the UnitOfWork.")
        self.created_for.append(unit_of_work)
        return self.authenticator, self.memberships


def make_session(
    *,
    user_id: str = "user-1",
    session_id: str = "session-1",
    membership_id: str | None = "membership-1",
    context_version: int = 7,
) -> SessionDescriptor:
    return SessionDescriptor(
        session_id=ref(session_id),
        user_id=ref(user_id),
        assurance_context="test-assurance",
        active_membership_id=ref(membership_id) if membership_id else None,
        context_version=context_version,
    )


def make_membership(
    *,
    user_id: str = "user-1",
    membership_id: str = "membership-1",
    status: str = "active",
) -> ActiveMembershipContext:
    return ActiveMembershipContext(
        membership_id=ref(membership_id),
        user_id=ref(user_id),
        scope=ResourceScope.branch(ref("org-1"), ref("branch-1")),
        status=status,
    )


class IdentityRequestContextApiTests(unittest.TestCase):
    def setUp(self):
        self.extractor = TestCredentialExtractor()
        self.authenticator = TestSessionAuthenticator({"valid-secret": make_session()})
        self.memberships = TestMembershipContext({
            ("user-1", "membership-1"): make_membership(),
        })
        self.uow_factory = TestUnitOfWorkFactory()
        self.request_ports_factory = TestRequestPortsFactory(
            self.authenticator, self.memberships
        )
        self.app = FastAPI()
        self.app.state.identity_request_runtime = IdentityRequestRuntime(
            credential_extractor=self.extractor,
            request_ports_factory=self.request_ports_factory,
            unit_of_work_factory=self.uow_factory,
        )

        @self.app.get("/test/protected")
        def protected(subject: AuthorizationSubject = Depends(get_authorization_subject)):
            return {
                "user_id": subject.user.user_id.value,
                "session_id": subject.session.session_id.value,
                "membership_id": subject.membership.membership_id.value,
                "organization_id": subject.membership.scope.organization_id.value,
                "branch_id": subject.membership.scope.branch_id.value,
                "context_version": subject.session.context_version,
            }

        @self.app.get("/test/self-scoped")
        def self_scoped(authenticated=Depends(get_authenticated_session_request)):
            return {
                "user_id": authenticated.context.user.user_id.value,
                "session_id": authenticated.context.session.session_id.value,
                "membership_id": (
                    authenticated.context.session.active_membership_id.value
                    if authenticated.context.session.active_membership_id is not None
                    else None
                ),
                "tenant_bound": authenticated.unit_of_work.bound_subject is not None,
                "uow_exited": authenticated.unit_of_work.exited,
            }

        @self.app.get("/test/uow")
        def protected_uow(unit_of_work=Depends(get_identity_unit_of_work)):
            subject = unit_of_work.bound_subject
            return {
                "user_id": subject.user.user_id.value,
                "membership_id": subject.membership.membership_id.value,
            }

        self.client = TestClient(self.app)

    def test_missing_http_credential_is_rejected(self):
        response = self.client.get("/test/protected")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"]["code"], "AUTHENTICATION_REQUIRED")
        self.assertEqual(self.authenticator.seen_credentials, [])
        self.assertEqual(self.uow_factory.created, [])

    def test_invalid_or_revoked_session_is_rejected(self):
        response = self.client.get("/test/protected", headers={"x-test-session": "unknown"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"]["code"], "AUTHENTICATION_REQUIRED")

    def test_authenticated_session_without_selected_membership_is_denied(self):
        self.authenticator.sessions["no-membership"] = make_session(membership_id=None)
        response = self.client.get(
            "/test/protected", headers={"x-test-session": "no-membership"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"]["code"], "ACCESS_DENIED")

    def test_foreign_membership_is_not_resolved_for_authenticated_user(self):
        self.authenticator.sessions["foreign"] = make_session(
            user_id="user-a", membership_id="membership-b"
        )
        response = self.client.get("/test/protected", headers={"x-test-session": "foreign"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"]["code"], "RESOURCE_NOT_FOUND")
        self.assertEqual(self.memberships.calls[-1], ("user-a", "membership-b"))

    def test_mismatched_membership_owner_returned_by_adapter_is_denied(self):
        self.authenticator.sessions["mismatch"] = make_session(
            user_id="user-a", membership_id="membership-b"
        )
        self.memberships.contexts[("user-a", "membership-b")] = make_membership(
            user_id="user-b", membership_id="membership-b"
        )
        response = self.client.get("/test/protected", headers={"x-test-session": "mismatch"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"]["code"], "ACCESS_DENIED")

    def test_inactive_membership_is_denied(self):
        self.memberships.contexts[("user-1", "membership-1")] = make_membership(
            status="suspended"
        )
        response = self.client.get(
            "/test/protected", headers={"x-test-session": "valid-secret"}
        )
        self.assertEqual(response.status_code, 403)

    def test_platform_scope_cannot_be_resolved_as_an_organization_membership(self):
        self.memberships.contexts[("user-1", "membership-1")] = ActiveMembershipContext(
            membership_id=ref("membership-1"),
            user_id=ref("user-1"),
            scope=ResourceScope.platform(),
            status="active",
        )
        response = self.client.get(
            "/test/protected", headers={"x-test-session": "valid-secret"}
        )
        self.assertEqual(response.status_code, 403)

    def test_client_supplied_identity_and_tenant_headers_are_ignored(self):
        response = self.client.get(
            "/test/protected",
            headers={
                "x-test-session": "valid-secret",
                "x-user-id": "attacker-user",
                "x-membership-id": "attacker-membership",
                "x-organization-id": "attacker-org",
                "x-branch-id": "attacker-branch",
                "x-context-version": "999999",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "user_id": "user-1",
            "session_id": "session-1",
            "membership_id": "membership-1",
            "organization_id": "org-1",
            "branch_id": "branch-1",
            "context_version": 7,
        })

    def test_authoritative_session_context_version_is_propagated(self):
        response = self.client.get(
            "/test/protected", headers={"x-test-session": "valid-secret"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["context_version"], 7)

    def test_session_and_membership_reads_use_the_active_request_unit_of_work(self):
        response = self.client.get(
            "/test/protected", headers={"x-test-session": "valid-secret"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.request_ports_factory.created_for), 1)
        self.assertIs(self.request_ports_factory.created_for[0], self.uow_factory.created[0])

    def test_failed_membership_resolution_exits_request_unit_of_work(self):
        response = self.client.get("/test/protected", headers={"x-test-session": "unknown"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(len(self.uow_factory.created), 1)
        self.assertTrue(self.uow_factory.created[0].exited)

    def test_resolved_subject_is_bound_to_request_unit_of_work(self):
        response = self.client.get("/test/uow", headers={"x-test-session": "valid-secret"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "user_id": "user-1",
            "membership_id": "membership-1",
        })
        self.assertEqual(len(self.uow_factory.created), 1)
        unit = self.uow_factory.created[0]
        self.assertIsNotNone(unit.bound_subject)
        self.assertTrue(unit.exited)

    def test_authenticated_session_without_membership_can_use_self_scoped_dependency(self):
        self.authenticator.sessions["pre-membership"] = make_session(
            user_id="user-pre", session_id="session-pre", membership_id=None
        )
        response = self.client.get(
            "/test/self-scoped", headers={"x-test-session": "pre-membership"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "user_id": "user-pre",
            "session_id": "session-pre",
            "membership_id": None,
            "tenant_bound": False,
            "uow_exited": False,
        })
        self.assertEqual(len(self.uow_factory.created), 1)
        self.assertTrue(self.uow_factory.created[0].exited)

    def test_self_scoped_dependency_does_not_trust_client_identity_headers(self):
        response = self.client.get(
            "/test/self-scoped",
            headers={
                "x-test-session": "valid-secret",
                "x-user-id": "attacker-user",
                "x-membership-id": "attacker-membership",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user_id"], "user-1")
        self.assertEqual(response.json()["membership_id"], "membership-1")
        self.assertFalse(response.json()["tenant_bound"])

    def test_self_scoped_dependency_rejects_invalid_session(self):
        response = self.client.get(
            "/test/self-scoped", headers={"x-test-session": "not-valid"}
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"]["code"], "AUTHENTICATION_REQUIRED")
        self.assertTrue(self.uow_factory.created[0].exited)

    def test_missing_runtime_fails_closed(self):
        self.app.state.identity_request_runtime = None
        response = self.client.get(
            "/test/protected", headers={"x-test-session": "valid-secret"}
        )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json()["detail"]["code"], "IDENTITY_RUNTIME_UNAVAILABLE"
        )


if __name__ == "__main__":
    unittest.main()
