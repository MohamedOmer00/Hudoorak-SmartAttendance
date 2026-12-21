import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models import User

engine = create_engine("sqlite://")
User.__table__.create(engine)

with Session(engine) as db:
    db.add(User(
        email="duplicate@example.com",
        phone=None,
        password_hash="test-hash-1",
    ))
    db.commit()

with Session(engine) as db:
    db.add(User(
        email="duplicate@example.com",
        phone=None,
        password_hash="test-hash-2",
    ))

    try:
        db.commit()
        raise AssertionError("Duplicate email was accepted")
    except IntegrityError:
        db.rollback()
        print("DUPLICATE EMAIL: PASS")

with Session(engine) as db:
    db.add(User(
        email=None,
        phone="+249900000001",
        password_hash="test-hash-3",
    ))
    db.commit()

with Session(engine) as db:
    db.add(User(
        email=None,
        phone="+249900000001",
        password_hash="test-hash-4",
    ))

    try:
        db.commit()
        raise AssertionError("Duplicate phone was accepted")
    except IntegrityError:
        db.rollback()
        print("DUPLICATE PHONE: PASS")

engine.dispose()
