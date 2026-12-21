from __future__ import annotations

import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base
from backend.models import BiometricConsent, Branch, FaceEmbedding, Organization, Student
from backend.models.local_gate_audit_event import LocalGateAuditEvent
from backend.modules.biometric_consent import (
    create_embedding, grant_consent, withdraw_consent,
)


class BiometricConsentServiceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        tables = [Organization.__table__, Branch.__table__, Student.__table__,
                  BiometricConsent.__table__, FaceEmbedding.__table__,
                  LocalGateAuditEvent.__table__]
        Base.metadata.create_all(self.engine, tables=tables)
        self.factory = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)
        with self.factory.begin() as db:
            org = Organization(name="Test University", code="TEST")
            db.add(org)
            db.flush()
            branch = Branch(organization_id=org.id, name="Main", code="MAIN")
            db.add(branch)
            db.flush()
            student = Student(organization_id=org.id, branch_id=branch.id,
                              student_code="S-1", full_name="Synthetic Student")
            other = Student(organization_id=org.id, branch_id=branch.id,
                            student_code="S-2", full_name="Other Student")
            db.add_all([student, other])
            db.flush()
            self.student_id, self.other_student_id = student.id, other.id

    def tearDown(self):
        self.engine.dispose()

    def test_grant_creates_history_and_uses_authenticated_actor(self):
        with self.factory() as db:
            row = grant_consent(db, self.student_id, "attendance", "v1", "admin", "root-user")
            self.assertEqual(row.action, "granted")
            audit = db.scalar(select(LocalGateAuditEvent))
            self.assertEqual(audit.actor_id, "root-user")
            self.assertEqual(audit.actor_type, "local_admin")
            self.assertEqual(audit.action, "biometric.consent.granted")

    def test_embedding_requires_current_grant_and_is_not_returned(self):
        with self.factory() as db:
            with self.assertRaises(HTTPException):
                create_embedding(db, self.student_id, "attendance", "model", "1", b"secret",
                                 512, True, "root-user")
            consent = grant_consent(db, self.student_id, "attendance", "v1", "admin", "root-user")
            result = create_embedding(db, self.student_id, "attendance", "model", "1",
                                      b"secret-vector", 512, True, "root-user")
            self.assertEqual(result["consent_id"], consent.id)
            self.assertNotIn("embedding_data", result)
            self.assertNotIn("secret-vector", str(result))

    def test_student_cannot_use_another_students_consent(self):
        with self.factory() as db:
            grant_consent(db, self.other_student_id, "attendance", "v1", "admin", "root-user")
            with self.assertRaises(HTTPException):
                create_embedding(db, self.student_id, "attendance", "model", "1",
                                 b"vector", 512, True, "root-user")

    def test_withdraw_appends_history_deletes_embeddings_and_is_idempotent(self):
        with self.factory() as db:
            grant_consent(db, self.student_id, "attendance", "v1", "admin", "root-user")
            create_embedding(db, self.student_id, "attendance", "model", "1",
                             b"private-vector", 512, True, "root-user")
            result = withdraw_consent(db, self.student_id, "attendance", "v1",
                                      "admin", "root-user")
            self.assertEqual(result["deleted_embeddings"], 1)
            self.assertEqual(db.scalar(select(func.count()).select_from(FaceEmbedding)), 0)
            history = db.scalars(select(BiometricConsent).order_by(BiometricConsent.id)).all()
            self.assertEqual([x.action for x in history], ["granted", "withdrawn"])
            repeated = withdraw_consent(db, self.student_id, "attendance", "v1",
                                        "admin", "root-user")
            self.assertTrue(repeated["already_withdrawn"])
            self.assertEqual(db.scalar(select(func.count()).select_from(BiometricConsent)), 2)
            actions = set(db.scalars(select(LocalGateAuditEvent.action)).all())
            self.assertIn("biometric.embedding.deleted", actions)
            self.assertIn("biometric.consent.withdrawn", actions)

    def test_withdrawal_denies_new_embedding(self):
        with self.factory() as db:
            grant_consent(db, self.student_id, "attendance", "v1", "admin", "root-user")
            withdraw_consent(db, self.student_id, "attendance", "v1", "admin", "root-user")
            with self.assertRaises(HTTPException):
                create_embedding(db, self.student_id, "attendance", "model", "1",
                                 b"vector", 512, True, "root-user")

    def test_audit_failure_rolls_back_consent(self):
        def fail_audit(mapper, connection, target):
            raise RuntimeError("simulated audit failure")

        event.listen(LocalGateAuditEvent, "before_insert", fail_audit)
        try:
            with self.factory() as db:
                with self.assertRaises(RuntimeError):
                    grant_consent(db, self.student_id, "attendance", "v1",
                                  "admin", "root-user")
                self.assertEqual(db.scalar(select(func.count()).select_from(BiometricConsent)), 0)
        finally:
            event.remove(LocalGateAuditEvent, "before_insert", fail_audit)


if __name__ == "__main__":
    unittest.main()
