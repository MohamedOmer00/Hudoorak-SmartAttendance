import unittest

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.database import Base
from backend.models.user import User
from backend.modules.accounts.application.account_service import (
    AccountConflictError,
    AccountValidationError,
    authenticate_account,
    create_account,
)


class AccountServiceHud03ATests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(
            cls.engine,
            tables=[User.__table__],
        )

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        self.connection = self.engine.connect()
        self.transaction = self.connection.begin()
        self.db = Session(bind=self.connection)

    def tearDown(self):
        self.db.close()
        if self.transaction.is_active:
            self.transaction.rollback()
        self.connection.close()

    def test_create_email_account(self):
        user = create_account(
            self.db,
            password="Strong-Test-Password-2026!",
            email="  TEST.User@Example.COM ",
        )

        self.assertEqual(user.email, "test.user@example.com")
        self.assertIsNotNone(user.password_hash)
        self.assertNotEqual(
            user.password_hash,
            "Strong-Test-Password-2026!",
        )

    def test_create_phone_account(self):
        user = create_account(
            self.db,
            password="Strong-Test-Password-2026!",
            phone="+12025550123",
        )

        self.assertEqual(user.phone, "+12025550123")

    def test_create_account_with_email_and_phone(self):
        user = create_account(
            self.db,
            password="Strong-Test-Password-2026!",
            email="both@example.com",
            phone="+12025550124",
        )

        self.assertEqual(user.email, "both@example.com")
        self.assertEqual(user.phone, "+12025550124")

    def test_duplicate_email_rejected(self):
        create_account(
            self.db,
            password="Strong-Test-Password-2026!",
            email="duplicate@example.com",
        )

        with self.assertRaises(AccountConflictError):
            create_account(
                self.db,
                password="Another-Strong-Password-2026!",
                email="DUPLICATE@example.com",
            )

    def test_duplicate_phone_rejected(self):
        create_account(
            self.db,
            password="Strong-Test-Password-2026!",
            phone="+12025550125",
        )

        with self.assertRaises(AccountConflictError):
            create_account(
                self.db,
                password="Another-Strong-Password-2026!",
                phone="+12025550125",
            )

    def test_failed_insert_does_not_break_outer_transaction(self):
        create_account(
            self.db,
            password="Strong-Test-Password-2026!",
            email="existing@example.com",
        )

        with self.assertRaises(AccountConflictError):
            create_account(
                self.db,
                password="Another-Strong-Password-2026!",
                email="existing@example.com",
            )

        # The same session must remain usable after the failed insert.
        another_user = create_account(
            self.db,
            password="Strong-Test-Password-2026!",
            email="another@example.com",
        )

        self.assertIsNotNone(another_user.id)
        self.assertTrue(self.db.is_active)

    def test_successful_login_updates_last_login(self):
        user = create_account(
            self.db,
            password="Strong-Test-Password-2026!",
            email="login@example.com",
        )

        self.assertIsNone(user.last_login_at)

        authenticated = authenticate_account(
            self.db,
            "LOGIN@example.com",
            "Strong-Test-Password-2026!",
        )

        self.assertIsNotNone(authenticated)
        self.assertIsNotNone(authenticated.last_login_at)

    def test_wrong_password_does_not_update_last_login(self):
        user = create_account(
            self.db,
            password="Strong-Test-Password-2026!",
            email="wrong-password@example.com",
        )

        result = authenticate_account(
            self.db,
            "wrong-password@example.com",
            "Incorrect-Password!",
        )

        self.assertIsNone(result)
        self.assertIsNone(user.last_login_at)

    def test_inactive_account_cannot_login(self):
        user = create_account(
            self.db,
            password="Strong-Test-Password-2026!",
            email="inactive@example.com",
        )
        user.is_active = False
        self.db.flush()

        result = authenticate_account(
            self.db,
            "inactive@example.com",
            "Strong-Test-Password-2026!",
        )

        self.assertIsNone(result)

    def test_missing_contact_rejected(self):
        with self.assertRaises(AccountValidationError):
            create_account(
                self.db,
                password="Strong-Test-Password-2026!",
            )

    def test_empty_password_rejected(self):
        with self.assertRaises(AccountValidationError):
            create_account(
                self.db,
                password="",
                email="empty-password@example.com",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
