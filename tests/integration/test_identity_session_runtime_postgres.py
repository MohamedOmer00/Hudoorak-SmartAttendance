"""Disposable-PostgreSQL tests for SessionStore, SessionAuthenticator and request composition."""
from __future__ import annotations

import hashlib
import os
import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from backend.modules.identity.application.request_context import (
    resolve_request_authorization_subject,
)
from backend.modules.identity.domain.errors import (
    Conflict,
    NotFoundOrOutOfScope,
    Unauthenticated,
)
from backend.modules.identity.domain.records import NewUser, NewUserContact, NewMembership
from backend.modules.identity.domain.value_objects import OpaqueReference, PasswordHash
from backend.modules.identity.infrastructure.sqlalchemy_session_adapters import (
    SqlAlchemyIdentityRequestPortsFactory,
    SqlAlchemySessionAuthenticator,
    SqlAlchemySessionStore,
)
from backend.modules.identity.infrastructure.sqlalchemy_uow import (
    SqlAlchemyIdentityUnitOfWorkFactory,
)

DATABASE_URL = os.getenv("HUDOORAK_IDENTITY_REPO_TEST_DATABASE_URL")
ADMIN_DATABASE_URL = os.getenv("HUDOORAK_TEST_ADMIN_DATABASE_URL")
EXPECTED_LOGIN = "hudoorak_identity_repo_test"
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1"}
ALLOWED_DATABASES = {"hudoorak_test"}


def ref(value) -> OpaqueReference:
    return OpaqueReference(str(value))


@unittest.skipUnless(
    DATABASE_URL and ADMIN_DATABASE_URL,
    "requires the dedicated identity-test login and admin URL for disposable PostgreSQL",
)
class IdentitySessionRuntimePostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        app_url = make_url(DATABASE_URL)
        admin_url = make_url(ADMIN_DATABASE_URL)
        if app_url.get_backend_name() != "postgresql" or admin_url.get_backend_name() != "postgresql":
            raise RuntimeError("Session runtime tests require PostgreSQL.")
        if app_url.host not in ALLOWED_HOSTS or admin_url.host not in ALLOWED_HOSTS:
            raise RuntimeError("Session runtime tests refuse non-local PostgreSQL hosts.")
        if app_url.database not in ALLOWED_DATABASES or admin_url.database not in ALLOWED_DATABASES:
            raise RuntimeError("Session runtime tests refuse non-disposable databases.")
        if app_url.username != EXPECTED_LOGIN:
            raise RuntimeError("Session runtime tests require the restricted identity test login.")

        cls.engine = create_engine(
            DATABASE_URL,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=0,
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
                raise AssertionError("Session tests connected using an unexpected role/database.")
            if tuple(row[2:]) != (False, False, False, False, False):
                raise AssertionError("The identity test role must not have elevated PostgreSQL attributes.")
            connection.rollback()

        cls.addClassCleanup(cls.engine.dispose)
        cls.addClassCleanup(cls.admin_engine.dispose)

    def setUp(self) -> None:
        self.marker = uuid4().hex[:12]
        self.user_ids: set[str] = set()
        with self.admin_engine.begin() as connection:
            self.organization_id = connection.execute(
                text(
                    """
                    INSERT INTO public.organizations (name, code, status)
                    VALUES (:name, :code, 'active') RETURNING id
                    """
                ),
                {"name": f"Session runtime {self.marker}", "code": f"SR-{self.marker}"},
            ).scalar_one()
            self.branch_id = connection.execute(
                text(
                    """
                    INSERT INTO public.branches (organization_id, name, code, status)
                    VALUES (:organization_id, :name, :code, 'active') RETURNING id
                    """
                ),
                {
                    "organization_id": self.organization_id,
                    "name": f"Session runtime branch {self.marker}",
                    "code": f"SB-{self.marker}",
                },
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
            connection.execute(
                text("DELETE FROM public.branches WHERE id = :branch_id"),
                {"branch_id": self.branch_id},
            )
            connection.execute(
                text("DELETE FROM public.organizations WHERE id = :organization_id"),
                {"organization_id": self.organization_id},
            )

    def _active_user(self) -> str:
        now = datetime.now(timezone.utc)
        email = f"session-{self.marker}@example.test"
        with self.uow_factory() as uow:
            user = uow.users.add(
                NewUser(password_hash=PasswordHash("argon2id$session-runtime-test"))
            )
            user_id = user.user_id.value
            self.user_ids.add(user_id)
            contact = uow.contacts.add_pending(
                NewUserContact(
                    user_id=ref(user_id),
                    channel="email",
                    value_raw=email,
                    value_normalized=email,
                )
            )
            self.assertIsNotNone(
                uow.contacts.claim_verified(ref(user_id), contact.contact_id, email, now)
            )
            self.assertIsNotNone(
                uow.users.transition_status(ref(user_id), "pending", "active", now)
            )
        return user_id

    def _active_membership(self, user_id: str):
        with self.uow_factory() as uow:
            return uow.memberships.add(
                NewMembership(
                    user_id=ref(user_id),
                    organization_id=ref(self.organization_id),
                    branch_id=ref(self.branch_id),
                )
            )

    def test_issue_stores_only_digest_and_authenticates_current_persisted_session(self) -> None:
        user_id = self._active_user()
        now = datetime.now(timezone.utc)
        with self.uow_factory() as uow:
            store = SqlAlchemySessionStore(uow, clock=lambda: now)
            issued = store.create(
                user_id,
                "password",
                now + timedelta(hours=2),
                device_summary="test desktop",
            )

        self.assertGreaterEqual(len(issued.credential.value), 43)
        self.assertNotIn(issued.credential.value, repr(issued))
        expected_digest = hashlib.sha256(issued.credential.value.encode("utf-8")).digest()
        with self.admin_engine.connect() as connection:
            persisted = connection.execute(
                text(
                    """
                    SELECT credential_hash, assurance_context, active_membership_id,
                           last_seen_at, status
                    FROM public.identity_sessions WHERE id = :session_id
                    """
                ),
                {"session_id": issued.descriptor.session_id.value},
            ).one()
            self.assertEqual(bytes(persisted[0]), expected_digest)
            self.assertEqual(persisted[1], "password")
            self.assertIsNone(persisted[2])
            self.assertIsNone(persisted[3])
            self.assertEqual(persisted[4], "active")
            connection.rollback()

        with self.uow_factory() as uow:
            authenticator = SqlAlchemySessionAuthenticator(uow, clock=lambda: now)
            authenticated = authenticator.authenticate(issued.credential)
            self.assertEqual(authenticated, issued.descriptor)
            self.assertIsNone(
                authenticator.authenticate(type(issued.credential)("not-issued-secret"))
            )

    def test_request_ports_revalidate_selected_membership_and_bind_same_uow(self) -> None:
        user_id = self._active_user()
        membership = self._active_membership(user_id)
        now = datetime.now(timezone.utc)
        with self.uow_factory() as uow:
            store = SqlAlchemySessionStore(uow, clock=lambda: now)
            issued = store.create(
                user_id,
                "password+mfa",
                now + timedelta(hours=2),
                membership_context=membership.membership_id.value,
            )
            self.assertEqual(issued.descriptor.active_membership_id, membership.membership_id)

        with self.uow_factory() as uow:
            factory = SqlAlchemyIdentityRequestPortsFactory(clock=lambda: now)
            authenticator, memberships = factory.for_unit_of_work(uow)
            self.assertIs(authenticator._uow, uow)
            self.assertIs(memberships._uow, uow)

            subject = resolve_request_authorization_subject(
                issued.credential,
                session_authenticator=authenticator,
                membership_context=memberships,
            )
            self.assertEqual(subject.user.user_id.value, user_id)
            self.assertEqual(
                subject.membership.membership_id,
                membership.membership_id,
            )
            self.assertEqual(subject.session.context_version, 1)
            uow.bind_tenant_context(subject)
            self.assertEqual(uow.bound_subject, subject)

            exact_scope = subject.membership.scope
            memberships.assert_scope(subject.membership, exact_scope)
            with self.assertRaises(NotFoundOrOutOfScope):
                memberships.assert_scope(
                    subject.membership,
                    type(exact_scope).organization(ref(self.organization_id)),
                )

    def test_context_compare_and_set_and_session_inventory_are_owner_scoped(self) -> None:
        user_id = self._active_user()
        membership = self._active_membership(user_id)
        now = datetime.now(timezone.utc)
        with self.uow_factory() as uow:
            store = SqlAlchemySessionStore(uow, clock=lambda: now)
            issued = store.create(user_id, "password", now + timedelta(hours=1))
            selected = store.compare_and_set_membership_context(
                user_id,
                issued.descriptor.session_id.value,
                membership.membership_id.value,
                1,
            )
            self.assertEqual(selected.context_version, 2)
            with self.assertRaises(Conflict):
                store.compare_and_set_membership_context(
                    user_id,
                    issued.descriptor.session_id.value,
                    membership.membership_id.value,
                    1,
                )
            with self.assertRaises(NotFoundOrOutOfScope):
                store.compare_and_set_membership_context(
                    str(uuid4()),
                    issued.descriptor.session_id.value,
                    membership.membership_id.value,
                    2,
                )
            current = store.get_current(user_id, issued.descriptor.session_id.value)
            self.assertEqual(current.context_version, 2)
            items = store.list_active(user_id, current_session_id=issued.descriptor.session_id.value)
            self.assertEqual(len(items), 1)
            self.assertTrue(items[0].is_current)
            self.assertIsNone(store.get_current(str(uuid4()), issued.descriptor.session_id.value))

    def test_authenticator_rejects_expired_revoked_and_ineligible_selected_membership(self) -> None:
        user_id = self._active_user()
        membership = self._active_membership(user_id)
        now = datetime.now(timezone.utc)
        with self.uow_factory() as uow:
            store = SqlAlchemySessionStore(uow, clock=lambda: now)
            selected = store.create(
                user_id,
                "password",
                now + timedelta(hours=1),
                membership_context=membership.membership_id.value,
            )
            expired = store.create(
                user_id,
                "password",
                now + timedelta(minutes=10),
            )
            revoked = store.create(
                user_id,
                "password",
                now + timedelta(hours=1),
            )
            self.assertTrue(store.revoke(user_id, revoked.descriptor.session_id.value).consumed)
            self.assertIsNotNone(
                uow.memberships.transition_status(
                    ref(user_id),
                    membership.membership_id,
                    "active",
                    "suspended",
                    now + timedelta(minutes=1),
                )
            )

        with self.uow_factory() as uow:
            future = now + timedelta(minutes=30)
            authenticator = SqlAlchemySessionAuthenticator(uow, clock=lambda: future)
            self.assertIsNone(authenticator.authenticate(expired.credential))
            self.assertIsNone(authenticator.authenticate(revoked.credential))
            self.assertIsNone(authenticator.authenticate(selected.credential))

    def test_store_revocation_count_and_idempotency(self) -> None:
        user_id = self._active_user()
        now = datetime.now(timezone.utc)
        with self.uow_factory() as uow:
            store = SqlAlchemySessionStore(uow, clock=lambda: now)
            first = store.create(user_id, "password", now + timedelta(hours=1))
            second = store.create(user_id, "password", now + timedelta(hours=1))
            third = store.create(user_id, "password", now + timedelta(hours=1))
            self.assertTrue(store.revoke(user_id, first.descriptor.session_id.value).consumed)
            self.assertFalse(store.revoke(user_id, first.descriptor.session_id.value).consumed)
            self.assertFalse(
                store.revoke(str(uuid4()), second.descriptor.session_id.value).consumed
            )
            self.assertEqual(
                store.revoke_all(user_id, except_session_id=third.descriptor.session_id.value),
                1,
            )
            self.assertIsNotNone(store.get_current(user_id, third.descriptor.session_id.value))
            self.assertIsNone(store.get_current(user_id, second.descriptor.session_id.value))


if __name__ == "__main__":
    unittest.main()
