from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """
    Create an Argon2id hash from a plain-text password.
    """
    if not isinstance(password, str) or not password:
        raise ValueError("Password must be a non-empty string.")

    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """
    Verify a plain-text password against its stored Argon2id hash.
    """
    if not isinstance(password, str) or not password:
        return False

    if not isinstance(password_hash, str) or not password_hash:
        return False

    try:
        return _password_hasher.verify(password_hash, password)
    except (
        VerifyMismatchError,
        VerificationError,
        InvalidHashError,
    ):
        return False


def needs_rehash(password_hash: str) -> bool:
    """
    Check whether a stored hash needs updated Argon2 parameters.
    """
    if not isinstance(password_hash, str) or not password_hash:
        return True

    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except (VerificationError, InvalidHashError):
        return True
