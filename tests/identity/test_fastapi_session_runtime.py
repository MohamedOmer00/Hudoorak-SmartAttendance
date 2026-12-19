from __future__ import annotations

import unittest
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.modules.identity.api.session_runtime import SESSION_COOKIE_NAME, router
from backend.modules.identity.domain.value_objects import SessionCredential
from backend.modules.identity.infrastructure.capability_uow import SqlAlchemyCapabilityUnitOfWorkFactory
from backend.modules.identity.infrastructure.postgres_bootstrap import BootstrapSessionContext

CONTEXT = BootstrapSessionContext(
    session_id=UUID("10000000-0000-0000-0000-000000000001"),
    user_id=UUID("20000000-0000-0000-0000-000000000002"),
    membership_id=UUID("30000000-0000-0000-0000-000000000003"),
    scope_type="branch",
    organization_id=17,
    branch_id=23,
    context_version=4,
    context_kind="tenant_membership",
)


class _Transaction:
    def __init__(self):
        self.is_active = True

    def commit(self):
        self.is_active = False

    def rollback(self):
        self.is_active = False


class _Connection:
    pass


class _Session:
    def __init__(self):
        self.tx = None
        self.conn = _Connection()
        self.closed = False

    def begin(self):
        self.tx = _Transaction()
        return self.tx

    def connection(self):
        return self.conn

    def close(self):
        self.closed = True


class _Bootstrap:
    def __init__(self):
        self.seen_credential = None

    def bootstrap(self, session, credential):
        self.seen_credential = credential
        if not isinstance(credential, SessionCredential):
            raise AssertionError("Cookie must be wrapped as SessionCredential.")
        return CONTEXT


class FastApiIdentityRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.session = _Session()
        self.bootstrap = _Bootstrap()
        self.factory = SqlAlchemyCapabilityUnitOfWorkFactory(
            lambda: self.session,
            bootstrap_adapter=self.bootstrap,
        )
        self.app = FastAPI()
        self.app.state.identity_uow_factory = self.factory
        self.app.include_router(router)
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()

    def test_request_cookie_bootstraps_and_returns_db_context(self):
        response = self.client.get(
            "/api/identity/session/context",
            cookies={SESSION_COOKIE_NAME: "opaque-test-session"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user_id"], str(CONTEXT.user_id))
        self.assertEqual(response.json()["scope_type"], "branch")
        self.assertIsInstance(self.bootstrap.seen_credential, SessionCredential)
        self.assertTrue(self.session.closed)
        self.assertFalse(self.session.tx.is_active)

    def test_missing_cookie_fails_before_opening_database_session(self):
        response = self.client.get("/api/identity/session/context")
        self.assertEqual(response.status_code, 401)
        self.assertIsNone(self.session.tx)
        self.assertIsNone(self.bootstrap.seen_credential)


if __name__ == "__main__":
    unittest.main()
