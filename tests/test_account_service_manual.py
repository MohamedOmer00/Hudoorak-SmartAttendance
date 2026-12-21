from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base
from backend.models.user import User

from backend.modules.accounts.application.account_service import (
    create_account,
    authenticate_account,
    AccountConflictError,
    AccountValidationError,
)


engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

Base.metadata.create_all(
    engine,
    tables=[User.__table__],
)

SessionLocal = sessionmaker(
    bind=engine,
    expire_on_commit=False,
)


def check(name, condition):
    if not condition:
        raise AssertionError(f"FAILED: {name}")

    print(f"PASS: {name}")


with SessionLocal() as db:

    # 1. Create account
    user = create_account(
        db,
        email=" Test.User@Example.com ",
        password="TestPassword123!",
    )

    db.commit()

    check("ACCOUNT CREATION", user.id is not None)

    # 2. Email normalization
    check(
        "EMAIL NORMALIZATION",
        user.email == "test.user@example.com",
    )

    # 3. Password is hashed
    check(
        "PASSWORD HASHED",
        user.password_hash != "TestPassword123!",
    )

    check(
        "ARGON2ID HASH",
        user.password_hash.startswith("$argon2id$"),
    )

    # 4. Correct login
    authenticated = authenticate_account(
        db,
        "TEST.USER@example.com",
        "TestPassword123!",
    )

    check(
        "CORRECT PASSWORD",
        authenticated is not None and authenticated.id == user.id,
    )

    # 5. Wrong password
    check(
        "WRONG PASSWORD REJECTED",
        authenticate_account(
            db,
            "test.user@example.com",
            "WrongPassword123!",
        ) is None,
    )

    # 6. Duplicate email
    try:
        create_account(
            db,
            email="test.user@example.com",
            password="AnotherPassword123!",
        )
        raise AssertionError("Duplicate email was accepted.")
    except AccountConflictError:
        check("DUPLICATE EMAIL REJECTED", True)

    # 7. Inactive account
    user.is_active = False
    db.commit()

    check(
        "INACTIVE ACCOUNT REJECTED",
        authenticate_account(
            db,
            "test.user@example.com",
            "TestPassword123!",
        ) is None,
    )

    # 8. Account without contact information
    try:
        create_account(
            db,
            password="TestPassword123!",
        )
        raise AssertionError("Account without contact was accepted.")
    except AccountValidationError:
        check("CONTACT INFORMATION REQUIRED", True)


engine.dispose()

print("\nALL ACCOUNT SERVICE TESTS PASSED.")
