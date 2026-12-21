import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from backend.core.security import (
    hash_password,
    verify_password,
    needs_rehash,
)

password = "Hudoorak-Test-Password-2026!"

hashed = hash_password(password)

assert hashed != password
assert hashed.startswith("$argon2id$")
assert verify_password(password, hashed)
assert not verify_password("Wrong-Password", hashed)
assert not verify_password("", hashed)
assert not verify_password(password, "invalid-hash")
assert needs_rehash(hashed) is False

print("PASSWORD HASHING: PASS")
print("ARGON2ID FORMAT: PASS")
print("CORRECT PASSWORD: PASS")
print("WRONG PASSWORD REJECTION: PASS")
print("EMPTY PASSWORD REJECTION: PASS")
print("INVALID HASH HANDLING: PASS")
print("REHASH CHECK: PASS")
