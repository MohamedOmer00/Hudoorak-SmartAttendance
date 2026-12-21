import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models import User

engine = create_engine("sqlite://")

User.__table__.create(engine)

print("TABLE EXISTS:", inspect(engine).has_table("users"))

with Session(engine) as db:
    user = User(
        email="test@example.com",
        phone=None,
        password_hash="test-hash-not-a-real-password",
    )

    db.add(user)
    db.commit()

    loaded = db.get(User, user.id)

    assert loaded is not None
    assert loaded.email == "test@example.com"
    assert loaded.is_active is True

    print("USER CREATION: PASS")
    print("USER ID:", loaded.id)
    print("ACTIVE:", loaded.is_active)

with Session(engine) as db:
    invalid_user = User(
        email=None,
        phone=None,
        password_hash="test-hash",
    )

    db.add(invalid_user)

    try:
        db.commit()
        raise AssertionError("Invalid user was accepted")
    except IntegrityError:
        db.rollback()
        print("EMAIL OR PHONE CONSTRAINT: PASS")

engine.dispose()
