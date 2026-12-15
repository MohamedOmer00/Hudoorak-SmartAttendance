"""PostgreSQL tests for scope-aware audit events and legal holds.

Set HUDOORAK_TEST_DATABASE_URL to a disposable database after applying Alembic
migrations. The class skips when that explicit setting is absent.
"""
from __future__ import annotations

import os
import unittest
from uuid import uuid4

from sqlalchemy import create_engine, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.models import Branch, Organization
from backend.models.audit_event import AuditEvent
from backend.models.retention_hold import RetentionHold


DATABASE_URL = os.getenv("HUDOORAK_TEST_DATABASE_URL")


@unittest.skipUnless(DATABASE_URL, "requires disposable PostgreSQL test database")
class ScopedAuditAndRetentionPostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine(DATABASE_URL, pool_pre_ping=True)
        cls.SessionFactory = sessionmaker(
            bind=cls.engine, autoflush=False, expire_on_commit=False
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()

    def setUp(self) -> None:
        self.suffix = uuid4().hex[:12]
        with self.SessionFactory.begin() as session:
            organization = Organization(
                name=f"Scope Test Organization {self.suffix}",
                code=f"ST-{self.suffix}",
                status="active",
            )
            session.add(organization)
            session.flush()
            branch = Branch(
                organization_id=organization.id,
                name=f"Scope Test Branch {self.suffix}",
                code=f"SB-{self.suffix}",
                status="active",
            )
            session.add(branch)
            session.flush()
            self.organization_id = organization.id
            self.branch_id = branch.id

    def tearDown(self) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                delete(RetentionHold).where(
                    or_(
                        RetentionHold.organization_id == self.organization_id,
                        RetentionHold.record_id == f"SHARED-{self.suffix}",
                    )
                )
            )
            connection.execute(
                delete(AuditEvent).where(
                    or_(
                        AuditEvent.organization_id == self.organization_id,
                        AuditEvent.target_id.in_([
                            f"P-{self.suffix}", f"O-{self.suffix}", f"B-{self.suffix}"
                        ]),
                    )
                )
            )
            connection.execute(delete(Branch).where(Branch.id == self.branch_id))
            connection.execute(
                delete(Organization).where(Organization.id == self.organization_id)
            )

    @staticmethod
    def _audit_event(
        *,
        scope_type: str,
        organization_id: int | None,
        branch_id: int | None,
        suffix: str,
    ) -> AuditEvent:
        return AuditEvent(
            scope_type=scope_type,
            organization_id=organization_id,
            branch_id=branch_id,
            actor_type="SYSTEM",
            actor_id="scope-test",
            action="scope.test",
            target_type="TEST",
            target_id=suffix,
            metadata_json={"test": suffix},
        )

    @staticmethod
    def _hold(
        *,
        scope_type: str,
        organization_id: int | None,
        branch_id: int | None,
        record_type: str = "AUDIT_EVENT",
        record_id: str,
    ) -> RetentionHold:
        return RetentionHold(
            scope_type=scope_type,
            organization_id=organization_id,
            branch_id=branch_id,
            record_type=record_type,
            record_id=record_id,
            reason="Integration-test legal hold",
            placed_by="scope-test-admin",
        )

    def test_audit_accepts_platform_organization_and_branch_scopes(self) -> None:
        with self.SessionFactory.begin() as session:
            session.add_all([
                self._audit_event(
                    scope_type="PLATFORM",
                    organization_id=None,
                    branch_id=None,
                    suffix=f"P-{self.suffix}",
                ),
                self._audit_event(
                    scope_type="ORGANIZATION",
                    organization_id=self.organization_id,
                    branch_id=None,
                    suffix=f"O-{self.suffix}",
                ),
                self._audit_event(
                    scope_type="BRANCH",
                    organization_id=self.organization_id,
                    branch_id=self.branch_id,
                    suffix=f"B-{self.suffix}",
                ),
            ])

        with self.SessionFactory() as session:
            count = session.scalar(
                select(func.count()).select_from(AuditEvent).where(
                    AuditEvent.target_id.in_([
                        f"P-{self.suffix}", f"O-{self.suffix}", f"B-{self.suffix}"
                    ])
                )
            )
        self.assertEqual(count, 3)

    def test_audit_rejects_inconsistent_scope_columns(self) -> None:
        with self.assertRaises(IntegrityError):
            with self.SessionFactory.begin() as session:
                session.add(
                    self._audit_event(
                        scope_type="PLATFORM",
                        organization_id=self.organization_id,
                        branch_id=None,
                        suffix=f"INVALID-{self.suffix}",
                    )
                )
                session.flush()

    def test_legal_hold_supports_three_scopes_and_separate_uniqueness(self) -> None:
        shared_record_id = f"SHARED-{self.suffix}"
        with self.SessionFactory.begin() as session:
            session.add_all([
                self._hold(
                    scope_type="PLATFORM",
                    organization_id=None,
                    branch_id=None,
                    record_id=shared_record_id,
                ),
                self._hold(
                    scope_type="ORGANIZATION",
                    organization_id=self.organization_id,
                    branch_id=None,
                    record_id=shared_record_id,
                ),
                self._hold(
                    scope_type="BRANCH",
                    organization_id=self.organization_id,
                    branch_id=self.branch_id,
                    record_id=shared_record_id,
                ),
            ])

        with self.assertRaises(IntegrityError):
            with self.SessionFactory.begin() as session:
                session.add(
                    self._hold(
                        scope_type="PLATFORM",
                        organization_id=None,
                        branch_id=None,
                        record_id=shared_record_id,
                    )
                )

        with self.assertRaises(IntegrityError):
            with self.SessionFactory.begin() as session:
                session.add(
                    self._hold(
                        scope_type="ORGANIZATION",
                        organization_id=self.organization_id,
                        branch_id=None,
                        record_id=shared_record_id,
                    )
                )

        with self.assertRaises(IntegrityError):
            with self.SessionFactory.begin() as session:
                session.add(
                    self._hold(
                        scope_type="BRANCH",
                        organization_id=self.organization_id,
                        branch_id=self.branch_id,
                        record_id=shared_record_id,
                    )
                )

    def test_non_audit_records_cannot_be_held_above_branch_scope(self) -> None:
        with self.assertRaises(IntegrityError):
            with self.SessionFactory.begin() as session:
                session.add(
                    self._hold(
                        scope_type="ORGANIZATION",
                        organization_id=self.organization_id,
                        branch_id=None,
                        record_type="GATE_EVENT",
                        record_id=f"INVALID-{self.suffix}",
                    )
                )

        with self.assertRaises(IntegrityError):
            with self.SessionFactory.begin() as session:
                session.add(
                    self._hold(
                        scope_type="PLATFORM",
                        organization_id=None,
                        branch_id=None,
                        record_type="GATE_CORRECTION",
                        record_id=f"INVALID-2-{self.suffix}",
                    )
                )


if __name__ == "__main__":
    unittest.main()
