from __future__ import annotations

import pytest
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.models import (
    BiometricConsent,
    Branch,
    FaceEmbedding,
    Organization,
    Student,
    User,
)


@pytest.fixture()
def biometric_db():
    """Create only the required biometric schema in an isolated in-memory DB."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    # Create parent tables before their dependent tables.
    Organization.__table__.create(engine)
    Branch.__table__.create(engine)
    # Student.user_id now references users; include its parent in this
    # deliberately minimal in-memory schema even when the link is NULL.
    User.__table__.create(engine)
    Student.__table__.create(engine)
    BiometricConsent.__table__.create(engine)
    FaceEmbedding.__table__.create(engine)

    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    try:
        yield factory, engine
    finally:
        engine.dispose()


def _make_student(db, suffix: str = "A") -> Student:
    organization = Organization(
        name=f"Biometric Test Organization {suffix}",
        code=f"BIO-ORG-{suffix}",
        status="active",
    )
    db.add(organization)
    db.flush()

    branch = Branch(
        organization_id=organization.id,
        name=f"Biometric Test Branch {suffix}",
        code=f"BIO-BR-{suffix}",
        status="active",
    )
    db.add(branch)
    db.flush()

    student = Student(
        organization_id=organization.id,
        branch_id=branch.id,
        student_code=f"BIO-ST-{suffix}",
        full_name=f"Synthetic Biometric Student {suffix}",
        status="active",
    )
    db.add(student)
    db.flush()
    return student


def _make_consent(db, student: Student, *, action: str = "granted") -> BiometricConsent:
    consent = BiometricConsent(
        student_id=student.id,
        purpose="face_recognition",
        action=action,
        policy_version="biometric-policy-v1",
        source="test_fixture",
    )
    db.add(consent)
    db.flush()
    return consent


def _make_embedding(
    db,
    student_id: int,
    consent_id: int,
    *,
    dimension: int = 512,
) -> FaceEmbedding:
    embedding = FaceEmbedding(
        student_id=student_id,
        consent_id=consent_id,
        model_name="test-face-model",
        model_version="test-v1",
        # Synthetic bytes only. No real face image or biometric sample is used.
        embedding_data=b"\x00" * (dimension * 4),
        embedding_dimension=dimension,
        embedding_dtype="float32",
        is_normalized=True,
        is_active=True,
    )
    db.add(embedding)
    return embedding


def test_biometric_schema_is_created_in_isolated_memory_database(biometric_db):
    _factory, engine = biometric_db

    tables = set(inspect(engine).get_table_names())
    assert {"organizations", "branches", "users", "students", "biometric_consents", "face_embeddings"}.issubset(tables)

    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1


def test_valid_consent_and_embedding_persist_with_relationships(biometric_db):
    factory, _engine = biometric_db

    with factory() as db:
        student = _make_student(db)
        consent = _make_consent(db, student)
        embedding = _make_embedding(db, student.id, consent.id)
        db.commit()

        loaded = db.get(FaceEmbedding, embedding.id)
        assert loaded is not None
        assert loaded.student.id == student.id
        assert loaded.consent.id == consent.id
        assert loaded.consent.student.id == student.id
        assert loaded.embedding_dimension == 512
        assert len(loaded.embedding_data) == 2048


def test_consent_action_check_constraint_rejects_unknown_action(biometric_db):
    factory, _engine = biometric_db

    with factory() as db:
        student = _make_student(db)
        invalid_consent = BiometricConsent(
            student_id=student.id,
            purpose="face_recognition",
            action="accepted",  # Not one of granted/withdrawn/expired.
            policy_version="biometric-policy-v1",
            source="test_fixture",
        )
        db.add(invalid_consent)

        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_embedding_dimension_check_rejects_zero(biometric_db):
    factory, _engine = biometric_db

    with factory() as db:
        student = _make_student(db)
        consent = _make_consent(db, student)
        _make_embedding(db, student.id, consent.id, dimension=0)

        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_embedding_foreign_keys_reject_unknown_student_and_consent(biometric_db):
    factory, _engine = biometric_db

    with factory() as db:
        student = _make_student(db)
        consent = _make_consent(db, student)
        db.commit()

        _make_embedding(db, student_id=999999, consent_id=consent.id)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        _make_embedding(db, student_id=student.id, consent_id=999999)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_restrict_foreign_keys_block_deleting_referenced_consent_and_student(biometric_db):
    factory, _engine = biometric_db

    with factory() as db:
        student = _make_student(db)
        consent = _make_consent(db, student)
        _make_embedding(db, student.id, consent.id)
        db.commit()

        db.delete(consent)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        db.delete(student)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_current_schema_documents_missing_student_consent_pair_guard(biometric_db):
    """Known schema gap: service validation must reject this cross-student link.

    The current schema has separate FKs for student_id and consent_id, but no
    composite constraint proving that both IDs belong to the same student.
    This test documents the present database behavior; it is not an accepted
    business rule. Replace it with a rejection test if a schema-level guard is
    introduced later.
    """
    factory, _engine = biometric_db

    with factory() as db:
        student_a = _make_student(db, "A")
        student_b = _make_student(db, "B")
        consent_b = _make_consent(db, student_b)

        mismatched = _make_embedding(db, student_a.id, consent_b.id)
        db.commit()

        assert mismatched.student_id == student_a.id
        assert mismatched.consent_id == consent_b.id
        assert mismatched.consent.student_id == student_b.id
        assert mismatched.student_id != mismatched.consent.student_id
