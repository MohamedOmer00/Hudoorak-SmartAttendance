"""PostgreSQL integration tests for the identity repositories and shared Unit of Work."""
from __future__ import annotations

import hashlib
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from backend.modules.identity.domain.errors import Conflict, ValidationFailed
from backend.modules.identity.domain.records import (
    NewIdentitySession,
    NewMembership,
    NewUser,
    NewUserContact,
)
from backend.modules.identity.domain.value_objects import (
    OpaqueReference,
    PasswordHash,
    SessionCredentialDigest,
)
from backend.modules.identity.infrastructure.sqlalchemy_uow import (
    SqlAlchemyIdentityUnitOfWorkFactory,
)

DATABASE_URL = os.getenv("HUDOORAK_IDENTITY_REPO_TEST_DATABASE_URL")
ADMIN_DATABASE_URL = os.getenv("HUDOORAK_TEST_ADMIN_DATABASE_URL")
EXPECTED_LOGIN = "hudoorak_identity_repo_test"
ALLOWED_DATABASES = {"hudoorak_test"}
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1"}


def ref(value) -> OpaqueReference:
    return OpaqueReference(str(value))


class _RollbackFixture(Exception):
    pass


@unittest.skipUnless(
    DATABASE_URL and ADMIN_DATABASE_URL,
    "requires the disposable PostgreSQL admin and restricted identity-repository test URLs",
)
class IdentityRepositoriesPostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        app_url = make_url(DATABASE_URL)
        admin_url = make_url(ADMIN_DATABASE_URL)
        if app_url.get_backend_name() != "postgresql" or admin_url.get_backend_name() != "postgresql":
            raise RuntimeError("Identity repository integration tests require PostgreSQL.")
        if app_url.host not in ALLOWED_HOSTS or admin_url.host not in ALLOWED_HOSTS:
            raise RuntimeError("Identity repository tests refuse non-local database hosts.")
        if app_url.database not in ALLOWED_DATABASES or admin_url.database not in ALLOWED_DATABASES:
            raise RuntimeError("Identity repository tests refuse databases outside the allowlist.")
        if app_url.username != EXPECTED_LOGIN:
            raise RuntimeError("Repository tests require the dedicated least-privilege test login.")

        cls.engine = create_engine(
            DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=0,
            connect_args={"connect_timeout": 5},
        )
        cls.admin_engine = create_engine(ADMIN_DATABASE_URL, pool_pre_ping=True)
        cls.session_factory = sessionmaker(
            bind=cls.engine, autoflush=False, expire_on_commit=False
        )
        cls.uow_factory = SqlAlchemyIdentityUnitOfWorkFactory(cls.session_factory)

        with cls.engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT current_user, current_database(),
                           r.rolsuper, r.rolcreatedb, r.rolcreaterole,
                           r.rolreplication, r.rolbypassrls
                    FROM pg_roles AS r WHERE r.rolname = current_user
                    """
                )
            ).one()
            if row[0] != EXPECTED_LOGIN or row[1] not in ALLOWED_DATABASES:
                raise AssertionError("Identity repository tests connected with an unexpected role/database.")
            if tuple(row[2:]) != (False, False, False, False, False):
                raise AssertionError("The identity repository test role must have no elevated attributes.")
            connection.rollback()

        cls.addClassCleanup(cls.engine.dispose)
        cls.addClassCleanup(cls.admin_engine.dispose)

    def setUp(self) -> None:
        self.marker = uuid4().hex[:12]
        self.user_ids: set[str] = set()
        self.organization_id: int | None = None
        self.branch_id: int | None = None
        with self.admin_engine.begin() as connection:
            self.organization_id = connection.execute(
                text(
                    """
                    INSERT INTO public.organizations (name, code, status)
                    VALUES (:name, :code, 'active') RETURNING id
                    """
                ),
                {"name": f"Identity repository test {self.marker}",
                 "code": f"IR-{self.marker}"},
            ).scalar_one()
            self.branch_id = connection.execute(
                text(
                    """
                    INSERT INTO public.branches (organization_id, name, code, status)
                    VALUES (:organization_id, :name, :code, 'active') RETURNING id
                    """
                ),
                {"organization_id": self.organization_id,
                 "name": f"Identity branch {self.marker}",
                 "code": f"IB-{self.marker}"},
            ).scalar_one()

    def tearDown(self) -> None:
        with self.admin_engine.begin() as connection:
            for user_id in self.user_ids:
                connection.execute(
                    text("DELETE FROM public.identity_sessions WHERE user_id = :user_id"),
                    {"user_id": user_id},
                )
                connection.execute(
                    text("DELETE FROM public.user_contacts WHERE user_id = :user_id"),
                    {"user_id": user_id},
                )
                connection.execute(
                    text("DELETE FROM public.memberships WHERE user_id = :user_id"),
                    {"user_id": user_id},
                )
                connection.execute(
                    text("DELETE FROM public.users WHERE id = :user_id"),
                    {"user_id": user_id},
                )
            if self.branch_id is not None:
                connection.execute(
                    text("DELETE FROM public.branches WHERE id = :branch_id"),
                    {"branch_id": self.branch_id},
                )
            if self.organization_id is not None:
                connection.execute(
                    text("DELETE FROM public.organizations WHERE id = :organization_id"),
                    {"organization_id": self.organization_id},
                )

    def _new_user(self, password: str = "argon2id$test-verifier") -> str:
        with self.uow_factory() as uow:
            user = uow.users.add(NewUser(password_hash=PasswordHash(password)))
            user_id = user.user_id.value
            uow.flush()
        self.user_ids.add(user_id)
        return user_id

    def _new_contact(self, user_id: str, value: str):
        with self.uow_factory() as uow:
            return uow.contacts.add_pending(
                NewUserContact(
                    user_id=ref(user_id),
                    channel="email",
                    value_raw=value,
                    value_normalized=value,
                )
            )

    def _activate_user(self, user_id: str) -> None:
        value = f"activate-{self.marker}-{uuid4().hex[:8]}@example.test"
        now = datetime.now(timezone.utc)
        with self.uow_factory() as uow:
            contact = uow.contacts.add_pending(
                NewUserContact(
                    user_id=ref(user_id),
                    channel="email",
                    value_raw=value,
                    value_normalized=value,
                )
            )
            self.assertIsNotNone(
                uow.contacts.claim_verified(ref(user_id), contact.contact_id, value, now)
            )
            self.assertIsNotNone(
                uow.users.transition_status(ref(user_id), "pending", "active", now)
            )

    def test_one_uow_composes_all_repositories_over_one_session(self) -> None:
        with self.uow_factory() as uow:
            user_a = uow.users.add(NewUser(password_hash=PasswordHash("argon2id$test-a")))
            user_b = uow.users.add(NewUser(password_hash=PasswordHash("argon2id$test-b")))
            id_a, id_b = user_a.user_id.value, user_b.user_id.value
            self.user_ids.update({id_a, id_b})

            session_ids = {
                id(uow._session),
                id(uow.users._session),
                id(uow.memberships._session),
                id(uow.sessions._session),
                id(uow.contacts._session),
            }
            self.assertEqual(len(session_ids), 1)
            backend_pids = {
                uow._session.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                uow.users._session.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                uow.memberships._session.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                uow.sessions._session.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                uow.contacts._session.execute(text("SELECT pg_backend_pid()")).scalar_one(),
            }
            self.assertEqual(len(backend_pids), 1)

            membership = uow.memberships.add(
                NewMembership(
                    user_id=ref(id_a),
                    organization_id=ref(self.organization_id),
                    branch_id=ref(self.branch_id),
                )
            )
            self.assertIsNotNone(
                uow.memberships.get_for_user(ref(id_a), membership.membership_id)
            )
            self.assertIsNone(
                uow.memberships.get_for_user(ref(id_b), membership.membership_id)
            )
            self.assertEqual(len(uow.memberships.list_for_user(ref(id_a))), 1)

            pending = uow.contacts.add_pending(
                NewUserContact(
                    user_id=ref(id_a),
                    channel="email",
                    value_raw="first@example.test",
                    value_normalized="first@example.test",
                )
            )
            verified = uow.contacts.claim_verified(
                ref(id_a), pending.contact_id, "first@example.test", datetime.now(timezone.utc)
            )
            self.assertIsNotNone(verified)
            self.assertTrue(uow.users.transition_status(
                ref(id_a), "pending", "active", datetime.now(timezone.utc)
            ))
            self.assertIsNone(uow.users.transition_status(
                ref(id_b), "pending", "active", datetime.now(timezone.utc)
            ))
            self.assertIsNotNone(
                uow.memberships.get_eligible_for_user(ref(id_a), membership.membership_id)
            )

            digest = SessionCredentialDigest(hashlib.sha256(b"not-the-raw-db-value").digest())
            now = datetime.now(timezone.utc)
            session = uow.sessions.add(
                NewIdentitySession(
                    user_id=ref(id_a),
                    credential_digest=digest,
                    assurance_context="password+mfa",
                    expires_at=now + timedelta(hours=2),
                    active_membership_id=membership.membership_id,
                    device_summary="test desktop",
                )
            )
            self.assertEqual(session.assurance_context, "password+mfa")
            self.assertIsNone(session.last_seen_at)
            self.assertEqual(
                uow.sessions.get_active_by_digest(digest, now).session_id,
                session.session_id,
            )
            changed = uow.sessions.compare_and_set_membership_context(
                ref(id_a), session.session_id, 1, None, now
            )
            self.assertEqual(changed.context_version, 2)
            self.assertIsNone(uow.sessions.compare_and_set_membership_context(
                ref(id_a), session.session_id, 1, membership.membership_id, now
            ))
            self.assertTrue(uow.sessions.touch_active(ref(id_a), session.session_id, now))
            self.assertEqual(len(uow.sessions.list_active_for_user(ref(id_a), now)), 1)

        with self.uow_factory() as uow:
            self.assertEqual(uow.users.get_for_authentication(ref(id_a)).password_hash.value,
                             "argon2id$test-a")
            self.assertIsNone(uow.users.get_by_id(ref(uuid4())))
            self.assertTrue(uow.sessions.revoke_for_user(
                ref(id_a), session.session_id, datetime.now(timezone.utc)
            ))
            self.assertFalse(uow.sessions.revoke_for_user(
                ref(id_a), session.session_id, datetime.now(timezone.utc)
            ))


    def test_membership_lifecycle_and_scope_conflict_translation(self) -> None:
        user_id = self._new_user()
        now = datetime.now(timezone.utc)
        with self.uow_factory() as uow:
            membership = uow.memberships.add(
                NewMembership(
                    user_id=ref(user_id),
                    organization_id=ref(self.organization_id),
                    branch_id=ref(self.branch_id),
                )
            )
            with self.assertRaises(Conflict):
                uow.memberships.add(
                    NewMembership(
                        user_id=ref(user_id),
                        organization_id=ref(self.organization_id),
                        branch_id=ref(self.branch_id),
                    )
                )
            suspended = uow.memberships.transition_status(
                ref(user_id), membership.membership_id, "active", "suspended", now
            )
            self.assertEqual(suspended.status, "suspended")
            self.assertIsNone(uow.memberships.get_eligible_for_user(
                ref(user_id), membership.membership_id
            ))
            ended = uow.memberships.transition_status(
                ref(user_id), membership.membership_id, "suspended", "ended",
                now + timedelta(minutes=1), "institutional separation",
            )
            self.assertEqual(ended.status, "ended")
            self.assertIsNotNone(ended.ended_at)
            self.assertEqual(ended.ended_reason, "institutional separation")

    def test_concurrent_primary_switches_leave_exactly_one_primary_contact(self) -> None:
        user_id = self._new_user()
        contact_a = self._new_contact(user_id, f"primary-a-{self.marker}@example.test")
        contact_b = self._new_contact(user_id, f"primary-b-{self.marker}@example.test")
        now = datetime.now(timezone.utc)
        with self.uow_factory() as uow:
            uow.contacts.claim_verified(
                ref(user_id), contact_a.contact_id,
                f"primary-a-{self.marker}@example.test", now
            )
            uow.contacts.claim_verified(
                ref(user_id), contact_b.contact_id,
                f"primary-b-{self.marker}@example.test", now
            )
        self._activate_user(user_id)
        barrier = threading.Barrier(2)

        def make_primary(contact_id: OpaqueReference):
            with self.uow_factory() as uow:
                barrier.wait(timeout=10)
                return uow.contacts.set_primary(ref(user_id), "email", contact_id)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = (
                executor.submit(make_primary, contact_a.contact_id),
                executor.submit(make_primary, contact_b.contact_id),
            )
            results = [future.result(timeout=20) for future in futures]
        self.assertTrue(all(result is not None for result in results))
        with self.uow_factory() as uow:
            contacts = uow.contacts.list_for_user(ref(user_id), "email")
            primary = [contact for contact in contacts if contact.is_primary]
            self.assertEqual(len(primary), 1)
            self.assertIn(primary[0].contact_id, {contact_a.contact_id, contact_b.contact_id})

    def test_concurrent_session_rotations_allow_only_one_replacement(self) -> None:
        user_id = self._new_user()
        self._activate_user(user_id)
        now = datetime.now(timezone.utc)
        old_digest = SessionCredentialDigest(
            hashlib.sha256(f"rotation-old-{self.marker}".encode()).digest()
        )
        replacement_digests = (
            SessionCredentialDigest(
                hashlib.sha256(f"rotation-a-{self.marker}".encode()).digest()
            ),
            SessionCredentialDigest(
                hashlib.sha256(f"rotation-b-{self.marker}".encode()).digest()
            ),
        )
        with self.uow_factory() as uow:
            session = uow.sessions.add(
                NewIdentitySession(
                    user_id=ref(user_id),
                    credential_digest=old_digest,
                    assurance_context="password",
                    expires_at=now + timedelta(hours=1),
                )
            )
        barrier = threading.Barrier(2)

        def rotate(replacement: SessionCredentialDigest):
            with self.uow_factory() as uow:
                barrier.wait(timeout=10)
                return uow.sessions.rotate_credential(
                    ref(user_id), session.session_id, old_digest,
                    replacement, now + timedelta(seconds=1)
                )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(rotate, digest) for digest in replacement_digests]
            results = [future.result(timeout=20) for future in futures]
        self.assertEqual(sum(result is not None for result in results), 1)
        with self.uow_factory() as uow:
            self.assertIsNone(uow.sessions.get_active_by_digest(old_digest, now + timedelta(seconds=2)))
            matches = [
                digest for digest in replacement_digests
                if uow.sessions.get_active_by_digest(digest, now + timedelta(seconds=2)) is not None
            ]
            self.assertEqual(len(matches), 1)

    def test_user_suspension_revokes_sessions_atomically_and_reactivation_does_not_restore_them(self) -> None:
        user_id = self._new_user()
        self._activate_user(user_id)
        now = datetime.now(timezone.utc)
        digest = SessionCredentialDigest(hashlib.sha256(f"session-suspend-{self.marker}".encode()).digest())
        with self.uow_factory() as uow:
            created = uow.sessions.add(
                NewIdentitySession(
                    user_id=ref(user_id),
                    credential_digest=digest,
                    assurance_context="password+mfa",
                    expires_at=now + timedelta(hours=1),
                )
            )

        with self.uow_factory() as uow:
            suspended = uow.users.transition_status(
                ref(user_id), "active", "suspended", now + timedelta(seconds=1)
            )
            self.assertEqual(suspended.status, "suspended")
            revoked = uow.sessions.get_for_user(ref(user_id), created.session_id)
            self.assertEqual(revoked.status, "revoked")
            self.assertIsNotNone(revoked.revoked_at)
            self.assertIsNone(uow.sessions.get_active_by_digest(digest, now + timedelta(seconds=2)))

        with self.uow_factory() as uow:
            reactivated = uow.users.transition_status(
                ref(user_id), "suspended", "active", now + timedelta(seconds=3)
            )
            self.assertEqual(reactivated.status, "active")
            self.assertEqual(
                uow.sessions.get_for_user(ref(user_id), created.session_id).status,
                "revoked",
            )
            self.assertIsNone(uow.sessions.get_active_by_digest(digest, now + timedelta(seconds=4)))

    def test_session_creation_requires_active_user_and_eligible_selected_membership(self) -> None:
        user_id = self._new_user()
        now = datetime.now(timezone.utc)
        digest = SessionCredentialDigest(hashlib.sha256(f"pending-{self.marker}".encode()).digest())
        with self.uow_factory() as uow:
            with self.assertRaises(ValidationFailed):
                uow.sessions.add(
                    NewIdentitySession(
                        user_id=ref(user_id),
                        credential_digest=digest,
                        assurance_context="password",
                        expires_at=now + timedelta(hours=1),
                    )
                )

        self._activate_user(user_id)
        with self.uow_factory() as uow:
            membership = uow.memberships.add(
                NewMembership(
                    user_id=ref(user_id),
                    organization_id=ref(self.organization_id),
                    branch_id=ref(self.branch_id),
                )
            )
            self.assertIsNotNone(
                uow.memberships.transition_status(
                    ref(user_id), membership.membership_id, "active", "suspended", now
                )
            )
            with self.assertRaises(ValidationFailed):
                uow.sessions.add(
                    NewIdentitySession(
                        user_id=ref(user_id),
                        credential_digest=SessionCredentialDigest(
                            hashlib.sha256(f"suspended-{self.marker}".encode()).digest()
                        ),
                        assurance_context="password",
                        expires_at=now + timedelta(hours=1),
                        active_membership_id=membership.membership_id,
                    )
                )

    def test_session_credential_rotation_is_atomic_and_rejects_replay(self) -> None:
        user_id = self._new_user()
        self._activate_user(user_id)
        now = datetime.now(timezone.utc)
        old_digest = SessionCredentialDigest(hashlib.sha256(f"old-{self.marker}".encode()).digest())
        new_digest = SessionCredentialDigest(hashlib.sha256(f"new-{self.marker}".encode()).digest())
        with self.uow_factory() as uow:
            session = uow.sessions.add(
                NewIdentitySession(
                    user_id=ref(user_id),
                    credential_digest=old_digest,
                    assurance_context="password",
                    expires_at=now + timedelta(hours=1),
                )
            )
        with self.uow_factory() as uow:
            rotated = uow.sessions.rotate_credential(
                ref(user_id), session.session_id, old_digest, new_digest,
                now + timedelta(seconds=1),
            )
            self.assertEqual(rotated.rotated_at, now + timedelta(seconds=1))
            self.assertEqual(rotated.session_id, session.session_id)
            self.assertIsNone(uow.sessions.get_active_by_digest(old_digest, now + timedelta(seconds=2)))
            self.assertEqual(
                uow.sessions.get_active_by_digest(new_digest, now + timedelta(seconds=2)).session_id,
                session.session_id,
            )
            self.assertIsNone(uow.sessions.rotate_credential(
                ref(user_id), session.session_id, old_digest,
                SessionCredentialDigest(hashlib.sha256(f"replay-{self.marker}".encode()).digest()),
                now + timedelta(seconds=3),
            ))

    def test_revoke_all_preserves_requested_session(self) -> None:
        user_id = self._new_user()
        self._activate_user(user_id)
        now = datetime.now(timezone.utc)
        created = []
        with self.uow_factory() as uow:
            for index in range(3):
                row = uow.sessions.add(
                    NewIdentitySession(
                        user_id=ref(user_id),
                        credential_digest=SessionCredentialDigest(
                            hashlib.sha256(f"session-{self.marker}-{index}".encode()).digest()
                        ),
                        assurance_context="password",
                        expires_at=now + timedelta(hours=1),
                    )
                )
                created.append(row.session_id)
        with self.uow_factory() as uow:
            revoked_count = uow.sessions.revoke_all_for_user(
                ref(user_id), now + timedelta(seconds=1), except_session_id=created[0]
            )
            self.assertEqual(revoked_count, 2)
            self.assertEqual(len(uow.sessions.list_active_for_user(
                ref(user_id), now + timedelta(seconds=1)
            )), 1)
            self.assertEqual(
                uow.sessions.get_for_user(ref(user_id), created[0]).status,
                "active",
            )

    def test_contact_primary_retirement_and_verified_contact_invariants(self) -> None:
        user_id = self._new_user()
        contact_a = self._new_contact(user_id, f"a-{self.marker}@example.test")
        contact_b = self._new_contact(user_id, f"b-{self.marker}@example.test")
        now = datetime.now(timezone.utc)

        with self.uow_factory() as uow:
            self.assertIsNotNone(uow.contacts.claim_verified(
                ref(user_id), contact_a.contact_id, f"a-{self.marker}@example.test", now
            ))
            self.assertIsNotNone(uow.contacts.claim_verified(
                ref(user_id), contact_b.contact_id, f"b-{self.marker}@example.test", now
            ))
            self.assertIsNotNone(uow.contacts.set_primary(
                ref(user_id), "email", contact_a.contact_id
            ))
            self.assertIsNotNone(uow.contacts.set_primary(
                ref(user_id), "email", contact_b.contact_id
            ))
            contacts = uow.contacts.list_for_user(ref(user_id), "email")
            primary = [item for item in contacts if item.is_primary]
            self.assertEqual([item.contact_id for item in primary], [contact_b.contact_id])
            self.assertTrue(uow.contacts.retire(
                ref(user_id), contact_a.contact_id, datetime.now(timezone.utc)
            ))

        with self.uow_factory() as uow:
            self.assertIsNotNone(uow.users.transition_status(
                ref(user_id), "pending", "active", datetime.now(timezone.utc)
            ))
            with self.assertRaises(ValidationFailed):
                uow.contacts.retire(
                    ref(user_id), contact_b.contact_id, datetime.now(timezone.utc)
                )

    def test_conflict_translation_uses_savepoint_and_outer_uow_remains_usable(self) -> None:
        user_a, user_b = self._new_user(), self._new_user()
        value = f"claim-{self.marker}@example.test"
        contact_a = self._new_contact(user_a, value)
        contact_b = self._new_contact(user_b, value)
        with self.uow_factory() as uow:
            uow.contacts.claim_verified(ref(user_a), contact_a.contact_id, value, datetime.now(timezone.utc))
            with self.assertRaises(Conflict):
                uow.contacts.claim_verified(ref(user_b), contact_b.contact_id, value, datetime.now(timezone.utc))
            # The failed savepoint must not poison the owning UnitOfWork.
            additional = uow.users.add(NewUser())
            self.user_ids.add(additional.user_id.value)
            uow.flush()

    def test_multi_repository_exception_rolls_back_every_write(self) -> None:
        marker_user_id = None
        with self.assertRaises(_RollbackFixture):
            with self.uow_factory() as uow:
                user = uow.users.add(NewUser())
                marker_user_id = user.user_id.value
                self.user_ids.add(marker_user_id)
                uow.contacts.add_pending(
                    NewUserContact(
                        user_id=user.user_id,
                        channel="phone",
                        value_raw="+12025550123",
                        value_normalized="+12025550123",
                    )
                )
                uow.flush()
                raise _RollbackFixture()
        with self.admin_engine.connect() as connection:
            self.assertEqual(
                connection.scalar(
                    text("SELECT count(*) FROM public.users WHERE id = :user_id"),
                    {"user_id": marker_user_id},
                ),
                0,
            )
            connection.rollback()

    def test_concurrent_contact_claim_allows_exactly_one_user(self) -> None:
        user_a, user_b = self._new_user(), self._new_user()
        value = f"race-{self.marker}@example.test"
        contact_a = self._new_contact(user_a, value)
        contact_b = self._new_contact(user_b, value)
        barrier = threading.Barrier(2)

        def claim(user_id: str, contact_id: OpaqueReference) -> str:
            with self.uow_factory() as uow:
                barrier.wait(timeout=10)
                try:
                    row = uow.contacts.claim_verified(
                        ref(user_id), contact_id, value, datetime.now(timezone.utc)
                    )
                    return "claimed" if row is not None else "not-found"
                except Conflict:
                    return "conflict"

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = (
                executor.submit(claim, user_a, contact_a.contact_id),
                executor.submit(claim, user_b, contact_b.contact_id),
            )
            results = [future.result(timeout=20) for future in futures]
        self.assertCountEqual(results, ["claimed", "conflict"])


if __name__ == "__main__":
    unittest.main()
