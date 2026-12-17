from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from backend.modules.identity.domain.errors import ValidationFailed
from backend.modules.identity.domain.records import NewIdentitySession
from backend.modules.identity.domain.value_objects import (
    OpaqueReference,
    PasswordHash,
    SessionCredentialDigest,
    SessionDescriptor,
    SessionSummary,
)
from backend.modules.identity.infrastructure.sqlalchemy_mapping import (
    integer_reference,
    parse_positive_integer_reference,
    parse_uuid_reference,
    uuid_reference,
)
from backend.modules.identity.application.session_credentials import issue_session_credential


class StrictIdentifierMappingTests(unittest.TestCase):
    def test_canonical_uuid_round_trip(self) -> None:
        identifier = uuid4()
        reference = uuid_reference(identifier)
        self.assertEqual(parse_uuid_reference(reference), identifier)
        self.assertEqual(parse_uuid_reference(str(identifier)), identifier)

    def test_noncanonical_or_malformed_uuid_is_rejected(self) -> None:
        identifier = str(uuid4())
        invalid = (
            identifier.upper(),
            "{" + identifier + "}",
            "urn:uuid:" + identifier,
            identifier.replace("-", ""),
            " " + identifier,
            identifier + " ",
            "",
            None,
            True,
        )
        for value in invalid:
            with self.subTest(value=value):
                with self.assertRaises(ValidationFailed):
                    parse_uuid_reference(value)

    def test_positive_integer_reference_round_trip(self) -> None:
        self.assertEqual(parse_positive_integer_reference(OpaqueReference("1")), 1)
        self.assertEqual(parse_positive_integer_reference("2147483647"), 2_147_483_647)
        self.assertEqual(integer_reference(19), OpaqueReference("19"))

    def test_noncanonical_or_out_of_range_integer_is_rejected(self) -> None:
        invalid = (
            "0",
            "-1",
            "+1",
            "01",
            " 1",
            "1 ",
            "١",
            "１２",
            "2147483648",
            "",
            None,
            True,
            1,
        )
        for value in invalid:
            with self.subTest(value=value):
                with self.assertRaises(ValidationFailed):
                    parse_positive_integer_reference(value)

    def test_database_integer_mapper_rejects_bool_and_invalid_values(self) -> None:
        for value in (True, False, 0, -1, 2_147_483_648, "1"):
            with self.subTest(value=value):
                with self.assertRaises(ValidationFailed):
                    integer_reference(value)


class IdentityCredentialAndRecordTests(unittest.TestCase):
    def test_session_digest_requires_exactly_32_immutable_bytes(self) -> None:
        digest = SessionCredentialDigest(b"x" * 32)
        self.assertEqual(len(digest.value), 32)
        self.assertNotIn("x" * 32, repr(digest))
        for invalid in (b"", b"x" * 31, b"x" * 33, bytearray(b"x" * 32), "x" * 32):
            with self.subTest(invalid_type=type(invalid).__name__):
                with self.assertRaises(ValueError):
                    SessionCredentialDigest(invalid)

    def test_session_descriptor_assurance_context_is_bounded(self) -> None:
        reference = OpaqueReference(str(uuid4()))
        SessionDescriptor(reference, reference, "password+mfa")
        for invalid in ("", "  ", " password", "x" * 65, None):
            with self.subTest(value=invalid):
                with self.assertRaises(ValueError):
                    SessionDescriptor(reference, reference, invalid)

    def test_session_summary_allows_unseen_activity(self) -> None:
        reference = OpaqueReference(str(uuid4()))
        now = datetime.now(timezone.utc)
        record = SessionSummary(
            session_id=reference,
            user_id=reference,
            is_current=True,
            created_at=now,
            last_seen_at=None,
        )
        self.assertIsNone(record.last_seen_at)

    def test_session_credential_factory_issues_random_secret_and_digest(self) -> None:
        first, first_digest = issue_session_credential()
        second, second_digest = issue_session_credential()
        self.assertGreaterEqual(len(first.value), 43)
        self.assertEqual(len(first_digest.value), 32)
        self.assertNotEqual(first.value, second.value)
        self.assertNotEqual(first_digest.value, second_digest.value)
        self.assertNotIn(first.value, repr(first_digest))

    def test_new_identity_session_requires_timezone_and_assurance(self) -> None:
        reference = OpaqueReference(str(uuid4()))
        digest = SessionCredentialDigest(b"d" * 32)
        expires = datetime.now(timezone.utc) + timedelta(hours=1)
        NewIdentitySession(
            user_id=reference,
            credential_digest=digest,
            assurance_context="password+mfa",
            expires_at=expires,
        )
        with self.assertRaises(ValueError):
            NewIdentitySession(
                user_id=reference,
                credential_digest=digest,
                assurance_context="",
                expires_at=expires,
            )
        with self.assertRaises(ValueError):
            NewIdentitySession(
                user_id=reference,
                credential_digest=digest,
                assurance_context="password",
                expires_at=datetime.now(),
            )
        with self.assertRaises(ValueError):
            NewIdentitySession(
                user_id=reference,
                credential_digest=b"not-a-typed-digest",
                assurance_context="password",
                expires_at=expires,
            )


if __name__ == "__main__":
    unittest.main()
