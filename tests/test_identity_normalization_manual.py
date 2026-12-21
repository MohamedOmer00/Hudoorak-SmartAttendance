import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from backend.core.identity import (
    normalize_email,
    normalize_phone,
    normalize_login_identifier,
)


assert normalize_email(" TEST@EXAMPLE.COM ") == "test@example.com"
print("EMAIL NORMALIZATION: PASS")

try:
    normalize_email("invalid-email")
    raise AssertionError("Invalid email was accepted")
except ValueError:
    print("INVALID EMAIL REJECTION: PASS")

local_phone = normalize_phone("0912345678")
international_phone = normalize_phone("+249912345678")

assert local_phone == international_phone
assert local_phone.startswith("+249")
print("SUDANESE PHONE NORMALIZATION: PASS")
print("NORMALIZED PHONE:", local_phone)

kind, value = normalize_login_identifier(" TEST@EXAMPLE.COM ")
assert kind == "email"
assert value == "test@example.com"
print("EMAIL LOGIN IDENTIFIER: PASS")

kind, value = normalize_login_identifier("0912345678")
assert kind == "phone"
assert value == local_phone
print("PHONE LOGIN IDENTIFIER: PASS")

try:
    normalize_phone("123")
    raise AssertionError("Invalid phone was accepted")
except ValueError:
    print("INVALID PHONE REJECTION: PASS")
