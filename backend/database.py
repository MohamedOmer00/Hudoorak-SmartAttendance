
import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker


# =========================================
# 1. تحديد موقع المشروع وقاعدة البيانات
# =========================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATABASE_PATH = PROJECT_ROOT / "attendance.db"


# =========================================
# 2. إعداد رابط قاعدة البيانات
# =========================================

DEFAULT_DATABASE_URL = (
    f"sqlite:///{DATABASE_PATH.as_posix()}"
)

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    DEFAULT_DATABASE_URL
)


# =========================================
# 3. إنشاء اتصال قاعدة البيانات
# =========================================

connect_args = {}

if DATABASE_URL.startswith("sqlite"):
    connect_args = {
        "check_same_thread": False
    }

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
    echo=False,
    # Never expose bound credentials/digests in SQLAlchemy engine logs or StatementError text.
    hide_parameters=True
)


# =========================================
# 4. تفعيل العلاقات في SQLite
# =========================================

if DATABASE_URL.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(
        dbapi_connection,
        connection_record
    ):

        cursor = dbapi_connection.cursor()

        cursor.execute("PRAGMA foreign_keys=ON")

        cursor.close()


# =========================================
# 5. إنشاء الأساس المشترك للجداول
# =========================================

class Base(DeclarativeBase):
    pass


# =========================================
# 6. إنشاء جلسات قاعدة البيانات
# =========================================

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False
)


# =========================================
# 7. توفير جلسة للاستخدام داخل API
# =========================================

def get_db():

    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()
