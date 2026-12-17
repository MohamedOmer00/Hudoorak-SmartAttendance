
from logging.config import fileConfig
from pathlib import Path
import sys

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

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            render_as_batch=DATABASE_URL.startswith("sqlite"),
            include_name=include_name,
            include_schemas=True,
        )

        with context.begin_transaction():
            if connection.dialect.name == "postgresql":
                # The connection user is a restricted migrator. DDL runs as the
                # dedicated NOLOGIN owner role only for this transaction; SET LOCAL
                # automatically resets when the Alembic transaction ends.
                connection.exec_driver_sql("SET LOCAL ROLE hudoorak_owner")
            context.run_migrations()


# =========================================
# 8. MIGRATION EXECUTION
# تحديد طريقة التنفيذ
# =========================================

if context.is_offline_mode():

    run_migrations_offline()

else:

    run_migrations_online()
