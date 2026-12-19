from __future__ import annotations

import unittest
from datetime import datetime, timezone
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.modules.identity.api.session_runtime import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    router,
)
from backend.modules.identity.domain.value_objects import PasswordHash
from backend.modules.identity.infrastructure.postgres_login import (
    IssuedLoginSession,
    LoginCredentialRecord,
)


class _LoginStore:
    def __init__(self, record=None):
        self.record = record
        self.lookup_identifier = None
        self.issued = 0
        self.blocked = False
        self.throttle_calls = 0

    def begin_login_attempt(self, identifier):
        self.throttle_calls += 1
        from backend.modules.identity.infrastructure.postgres_login import LoginThrottleDecision
        return LoginThrottleDecision(self.blocked, 120 if self.blocked else 0)

    def lookup(self, identifier):
        self.lookup_identifier = identifier
        return self.record

    def issue_verified_session(self, credential, identifier):
        self.issued += 1
        return IssuedLoginSession(
            session_id=UUID("70000000-0000-0000-0000-000000000001"),
            session_secret="opaque-session-cookie-secret",
            csrf_token="opaque-csrf-cookie-token",
            idle_expires_at=datetime.now(timezone.utc),
            absolute_expires_at=datetime.now(timezone.utc),
        )


class _PasswordHasher:
    def __init__(self, valid=True):
        self.valid = valid
        self.seen = None

    def verify(self, password, password_hash):
        self.seen = (password, password_hash)
        return self.valid


class FastApiPasswordLoginTests(unittest.TestCase):
    def setUp(self):
        self.record = LoginCredentialRecord(
            user_id=UUID("70000000-0000-0000-0000-000000000002"),
            account_state="active",
            credential_version=4,
            password_hash=PasswordHash("$argon2id$synthetic-test-hash"),
        )
        self.store = _LoginStore(self.record)
        self.hasher = _PasswordHasher()
        self.app = FastAPI()
        self.app.state.identity_login_store = self.store
        self.app.state.identity_password_hasher = self.hasher
        self.app.include_router(router)
        self.client = TestClient(self.app, base_url="https://testserver")

    def tearDown(self):
        self.client.close()

    def test_valid_email_verification_issues_secure_opaque_cookies(self):
        response = self.client.post(
            "/api/identity/session/login",
            json={"identifier": "  PERSON@EXAMPLE.ORG ", "password": " exact password "},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["authenticated"])
        self.assertEqual(self.store.lookup_identifier, "person@example.org")
        self.assertEqual(self.store.issued, 1)
        self.assertEqual(self.hasher.seen, (" exact password ", self.record.password_hash))
        self.assertIn(SESSION_COOKIE_NAME, response.cookies)
        self.assertIn(CSRF_COOKIE_NAME, response.cookies)
        session_cookie = next(
            cookie for cookie in response.headers.get_list("set-cookie")
            if cookie.startswith(SESSION_COOKIE_NAME + "=")
        )
        self.assertIn("httponly", session_cookie.lower())
        self.assertIn("secure", session_cookie.lower())
        self.assertIn("samesite=strict", session_cookie.lower())
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_invalid_password_does_not_issue_session(self):
        self.hasher.valid = False
        response = self.client.post(
            "/api/identity/session/login",
            json={"identifier": "person@example.org", "password": "wrong"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "The supplied credentials are invalid.")
        self.assertEqual(self.store.issued, 0)

    def test_inactive_account_uses_same_generic_authentication_error(self):
        self.store.record = LoginCredentialRecord(
            user_id=self.record.user_id,
            account_state="suspended",
            credential_version=4,
            password_hash=self.record.password_hash,
        )
        response = self.client.post(
            "/api/identity/session/login",
            json={"identifier": "person@example.org", "password": "correct"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "The supplied credentials are invalid.")
        self.assertEqual(self.store.issued, 0)

    def test_phone_must_be_canonical_e164(self):
        response = self.client.post(
            "/api/identity/session/login",
            json={"identifier": "0912345678", "password": "correct"},
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.store.issued, 0)

    def test_database_throttle_blocks_before_credential_lookup(self):
        self.store.blocked = True
        response = self.client.post(
            "/api/identity/session/login",
            json={"identifier": "person@example.org", "password": "correct"},
        )
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["retry-after"], "120")
        self.assertEqual(self.store.throttle_calls, 1)
        self.assertIsNone(self.store.lookup_identifier)
        self.assertEqual(self.store.issued, 0)

    def test_extra_fields_are_rejected(self):
        response = self.client.post(
            "/api/identity/session/login",
            json={
                "identifier": "person@example.org",
                "password": "correct",
                "user_id": "caller-controlled",
            },
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.store.issued, 0)


if __name__ == "__main__":
    unittest.main()
