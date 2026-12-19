"""Fail-closed disposable PostgreSQL fixture for G3 persistence tests."""
from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from tests.persistence_contract.models import G3Base


TEST_DATABASE = "hudoorak_g3_contract_test"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _validated_test_url():
    raw = os.environ.get("HUDOORAK_G3_TEST_DATABASE_URL")
    if not raw:
        raise RuntimeError(
            "HUDOORAK_G3_TEST_DATABASE_URL is required. "
            "The G3 suite refuses to run without an explicitly named disposable database."
        )
    url = make_url(raw)
    if url.get_backend_name() != "postgresql":
        raise RuntimeError("G3 tests require PostgreSQL; SQLite is not an acceptable substitute.")
    if url.host not in LOCAL_HOSTS or url.database != TEST_DATABASE:
        raise RuntimeError(
            "Refusing a non-loopback or non-allowlisted database. "
            f"Expected loopback host and database {TEST_DATABASE!r}."
        )
    if url.username != "postgres":
        raise RuntimeError("G3 fixture provisioning requires the disposable CI/local postgres test role.")
    if os.environ.get("HUDOORAK_G3_ALLOW_RESET") != "YES":
        raise RuntimeError("Set HUDOORAK_G3_ALLOW_RESET=YES only for a disposable G3 database; reset is refused by default.")
    return url


@pytest.fixture(scope="session")
def g3_engine():
    url = _validated_test_url()
    engine = create_engine(
        url,
        poolclass=NullPool,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
    )
    with engine.begin() as conn:
        version = conn.execute(text("SHOW server_version_num")).scalar_one()
        major = int(version) // 10000
        if major != 18:
            raise RuntimeError(f"G3 contract tests require PostgreSQL 18.x; found server_version_num={version}.")
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
        conn.execute(text("DROP SCHEMA IF EXISTS identity CASCADE"))
        conn.execute(text("DROP SCHEMA IF EXISTS academic CASCADE"))
        conn.execute(text("DROP SCHEMA IF EXISTS integration CASCADE"))
        conn.execute(text("CREATE SCHEMA identity"))
        conn.execute(text("CREATE SCHEMA academic"))
        conn.execute(text("CREATE SCHEMA integration"))
        conn.execute(text("DROP TABLE IF EXISTS public.students CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS public.branches CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS public.organizations CASCADE"))
    G3Base.metadata.create_all(engine)
    _install_append_only_guards(engine)
    yield engine
    G3Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS identity CASCADE"))
        conn.execute(text("DROP SCHEMA IF EXISTS academic CASCADE"))
        conn.execute(text("DROP SCHEMA IF EXISTS integration CASCADE"))
        conn.execute(text("DROP EXTENSION IF EXISTS btree_gist"))
    engine.dispose()


@pytest.fixture(autouse=True)
def reset_g3_database(g3_engine):
    """Rebuild only this disposable allowlisted database before each test."""
    G3Base.metadata.drop_all(g3_engine)
    with g3_engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS identity CASCADE"))
        conn.execute(text("DROP SCHEMA IF EXISTS academic CASCADE"))
        conn.execute(text("CREATE SCHEMA identity"))
        conn.execute(text("CREATE SCHEMA academic"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
    G3Base.metadata.create_all(g3_engine)
    _install_append_only_guards(g3_engine)
    yield
    G3Base.metadata.drop_all(g3_engine)


def _install_append_only_guards(engine):
    """Disposable-only enforcement for append-preserving attempts/results."""
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE OR REPLACE FUNCTION academic.reject_append_only_mutation()
            RETURNS trigger LANGUAGE plpgsql AS $g3$
            BEGIN
                RAISE EXCEPTION 'G3 append-only history row cannot be updated or deleted'
                    USING ERRCODE = '55000';
            END;
            $g3$
        """))
        conn.execute(text("""
            CREATE TRIGGER trg_g3_attempt_append_only
            BEFORE UPDATE OR DELETE ON academic.student_course_attempts
            FOR EACH ROW EXECUTE FUNCTION academic.reject_append_only_mutation()
        """))
        conn.execute(text("""
            CREATE TRIGGER trg_g3_result_append_only
            BEFORE UPDATE OR DELETE ON academic.course_results
            FOR EACH ROW EXECUTE FUNCTION academic.reject_append_only_mutation()
        """))
        for table_name in (
            "student_progression_decisions",
            "lecture_attendance_scores",
            "freeze_term_contexts",
            "freeze_course_contexts",
        ):
            conn.execute(text(f"""
                CREATE TRIGGER trg_g3_{table_name}_append_only
                BEFORE UPDATE OR DELETE ON academic.{table_name}
                FOR EACH ROW EXECUTE FUNCTION academic.reject_append_only_mutation()
            """))
