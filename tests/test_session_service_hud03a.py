import unittest

from datetime import timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.database import Base
from backend.models.user import User
from backend.models.user_session import UserSession

from backend.modules.accounts.application.session_service import (
    create_session,
    authenticate_session,
    rotate_session,
    revoke_session,
    revoke_all_sessions,
    SessionValidationError,
)


class SessionServiceTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")

        cls.tables = [
            User.__table__,
            UserSession.__table__,
        ]

        Base.metadata.create_all(
            cls.engine,
            tables=cls.tables,
        )

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        self.connection = self.engine.connect()
        self.transaction = self.connection.begin()
        self.db = Session(bind=self.connection)

        self.user = User(
            email="session-user@example.com",
            password_hash="test-hash",
            is_active=True,
        )

        self.other_user = User(
            email="session-other@example.com",
            password_hash="test-hash",
            is_active=True,
        )

        self.db.add_all([self.user, self.other_user])
        self.db.flush()

    def tearDown(self):
        self.db.close()

        if self.transaction.is_active:
            self.transaction.rollback()

        self.connection.close()

    def test_create_session_returns_secret_once(self):
        grant = create_session(self.db, self.user.id)

        self.assertTrue(grant.token)
        self.assertTrue(grant.session_id)
        self.assertGreater(grant.expires_at, grant.expires_at - timedelta(days=1))

        stored = self.db.get(UserSession, grant.session_id)

        self.assertIsNotNone(stored)
        self.assertNotEqual(stored.token_hash, grant.token)
        self.assertEqual(len(stored.token_hash), 64)

    def test_created_session_authenticates(self):
        grant = create_session(self.db, self.user.id)

        authenticated = authenticate_session(self.db, grant.token)

        self.assertIsNotNone(authenticated)
        self.assertEqual(authenticated.user_id, self.user.id)
        self.assertIsNotNone(authenticated.last_used_at)

    def test_invalid_token_is_rejected(self):
        self.assertIsNone(
            authenticate_session(self.db, "invalid-token")
        )

        self.assertIsNone(
            authenticate_session(self.db, None)
        )

    def test_expired_session_is_rejected(self):
        grant = create_session(self.db, self.user.id)

        stored = self.db.get(UserSession, grant.session_id)
        stored.expires_at = (
            stored.created_at.replace(tzinfo=None)
            - timedelta(seconds=1)
        )
        self.db.flush()

        self.assertIsNone(
            authenticate_session(self.db, grant.token)
        )

    def test_revoked_session_is_rejected(self):
        grant = create_session(self.db, self.user.id)

        self.assertTrue(
            revoke_session(
                self.db,
                self.user.id,
                grant.session_id,
            )
        )

        self.assertIsNone(
            authenticate_session(self.db, grant.token)
        )

    def test_inactive_user_session_is_rejected(self):
        grant = create_session(self.db, self.user.id)

        self.user.is_active = False
        self.db.flush()

        self.assertIsNone(
            authenticate_session(self.db, grant.token)
        )

    def test_rotation_invalidates_old_token(self):
        original = create_session(self.db, self.user.id)

        replacement = rotate_session(
            self.db,
            original.token,
        )

        self.assertIsNotNone(replacement)
        self.assertNotEqual(original.token, replacement.token)
        self.assertNotEqual(original.session_id, replacement.session_id)

        self.assertIsNone(
            authenticate_session(self.db, original.token)
        )

        self.assertIsNotNone(
            authenticate_session(self.db, replacement.token)
        )

    def test_rotated_token_cannot_be_rotated_twice(self):
        original = create_session(self.db, self.user.id)

        replacement = rotate_session(
            self.db,
            original.token,
        )

        self.assertIsNotNone(replacement)

        second_attempt = rotate_session(
            self.db,
            original.token,
        )

        self.assertIsNone(second_attempt)

    def test_rotation_rejects_inactive_user(self):
        original = create_session(self.db, self.user.id)

        self.user.is_active = False
        self.db.flush()

        self.assertIsNone(
            rotate_session(self.db, original.token)
        )

    def test_revoke_session_does_not_revoke_another_users_session(self):
        first = create_session(self.db, self.user.id)
        second = create_session(self.db, self.other_user.id)

        self.assertFalse(
            revoke_session(
                self.db,
                self.user.id,
                second.session_id,
            )
        )

        self.assertIsNotNone(
            authenticate_session(self.db, second.token)
        )

        self.assertTrue(
            revoke_session(
                self.db,
                self.user.id,
                first.session_id,
            )
        )

    def test_revoke_all_sessions(self):
        first = create_session(self.db, self.user.id)
        second = create_session(self.db, self.user.id)
        other = create_session(self.db, self.other_user.id)

        count = revoke_all_sessions(self.db, self.user.id)

        self.assertEqual(count, 2)

        self.assertIsNone(
            authenticate_session(self.db, first.token)
        )
        self.assertIsNone(
            authenticate_session(self.db, second.token)
        )
        self.assertIsNotNone(
            authenticate_session(self.db, other.token)
        )

    def test_session_lifetime_must_be_positive(self):
        with self.assertRaises(SessionValidationError):
            create_session(
                self.db,
                self.user.id,
                lifetime=timedelta(seconds=0),
            )

        with self.assertRaises(SessionValidationError):
            create_session(
                self.db,
                self.user.id,
                lifetime=timedelta(days=-1),
            )

    def test_inactive_user_cannot_create_session(self):
        self.user.is_active = False
        self.db.flush()

        with self.assertRaises(SessionValidationError):
            create_session(self.db, self.user.id)

    def test_database_stores_only_token_hash(self):
        grant = create_session(self.db, self.user.id)

        stored = self.db.scalar(
            select(UserSession).where(
                UserSession.id == grant.session_id
            )
        )

        self.assertNotEqual(stored.token_hash, grant.token)
        self.assertEqual(len(stored.token_hash), 64)


if __name__ == "__main__":
    unittest.main(verbosity=2)
