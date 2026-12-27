
from logging.config import fileConfig
from pathlib import Path
import sys

from sqlalchemy import text

from alembic import context


# =========================================
# 1. PROJECT ROOT - جذر المشروع
# =========================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# =========================================
# 2. DATABASE CONFIGURATION
# إعدادات قاعدة البيانات
# =========================================

from backend.database import (
    Base,
    DATABASE_URL,
    engine
)


# =========================================
# 3. REGISTER MODELS
# تسجيل جميع النماذج
# =========================================

import backend.models  # noqa: F401


# =========================================
# 4. ALEMBIC CONFIGURATION
# إعدادات الترحيلات
# =========================================

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


# =========================================
# 5. PROTECT EXISTING TABLES
# حماية الجداول القديمة
# =========================================

def include_name(name, type_, parent_names):
    if type_ == "table":
        # Alembic supplies the schema-qualified key in parent_names. This matters
        # for audit.audit_events: its metadata key is not just "audit_events".
        qualified_name = parent_names.get("schema_qualified_table_name", name)
        return (
            qualified_name in target_metadata.tables
            or name in target_metadata.tables
        )
    return True


# =========================================
# 6. OFFLINE MIGRATIONS
# الترحيلات دون اتصال مباشر
# =========================================

def run_migrations_offline():

    context.configure(
        url=DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        render_as_batch=DATABASE_URL.startswith("sqlite"),
        include_name=include_name,
        include_schemas=True,
    )

    with context.begin_transaction():
        context.run_migrations()


# =========================================
# 7. ONLINE MIGRATIONS
# الترحيلات مع اتصال قاعدة البيانات
# =========================================

def run_migrations_online():

    with engine.connect() as connection:

        # Alembic's default version_num column is VARCHAR(32). This repository
        # already uses revision identifiers longer than 32 characters. SQLite
        # does not enforce the length, but PostgreSQL does; widen the version
        # table before Alembic attempts to write those identifiers.
        if connection.dialect.name == "postgresql":
            with connection.begin():
                connection.execute(
                    text(
                        "CREATE TABLE IF NOT EXISTS alembic_version "
                        "(version_num VARCHAR(128) NOT NULL PRIMARY KEY)"
                    )
                )
                connection.execute(
                    text(
                        "ALTER TABLE alembic_version "
                        "ALTER COLUMN version_num TYPE VARCHAR(128)"
                    )
                )

        # SQLite batch migrations rebuild tables. Temporarily disable FK
        # enforcement on this migration connection so a referenced parent
        # table can be rebuilt without dropping historical child rows. Always
        # restore enforcement and validate every FK before the migration exits.
        sqlite_fk_checks_disabled = connection.dialect.name == "sqlite"
        if sqlite_fk_checks_disabled:
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()

        try:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
                render_as_batch=DATABASE_URL.startswith("sqlite"),
                include_name=include_name,
                include_schemas=True,
            )

            with context.begin_transaction():
                context.run_migrations()
        finally:
            if sqlite_fk_checks_disabled:
                connection.commit()
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")
                connection.commit()
                violations = connection.exec_driver_sql("PRAGMA foreign_key_check").all()
                if violations:
                    raise RuntimeError(
                        f"SQLite foreign-key violations after migration: {violations[:10]}"
                    )


# =========================================
# 8. MIGRATION EXECUTION
# تحديد طريقة التنفيذ
# =========================================

if context.is_offline_mode():

    run_migrations_offline()

else:

    run_migrations_online()
