from __future__ import annotations

import re

import phonenumbers
from phonenumbers import PhoneNumberFormat


def normalize_email(email: str) -> str:
    """
    Normalize an email address for consistent storage and lookup.
    """
    if not isinstance(email, str):
        raise ValueError("Email must be a string.")

    normalized = email.strip().casefold()

    if not normalized:
        raise ValueError("Email cannot be empty.")

    if any(char.isspace() for char in normalized):
        raise ValueError("Email cannot contain whitespace.")

    if len(normalized) > 254 or normalized.count("@") != 1:
        raise ValueError("Invalid email address.")

    local_part, domain = normalized.rsplit("@", 1)

    if not local_part or not domain or "." not in domain:
        raise ValueError("Invalid email address.")

    if local_part.startswith(".") or local_part.endswith("."):
        raise ValueError("Invalid email address.")

    if ".." in local_part or ".." in domain:
        raise ValueError("Invalid email address.")

    if not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+", local_part):
        raise ValueError("Invalid email address.")

    if not re.fullmatch(r"[a-z0-9.-]+", domain):
        raise ValueError("Invalid email address.")

    if domain.startswith("-") or domain.endswith("-"):
        raise ValueError("Invalid email address.")

    return normalized


def normalize_phone(
    phone: str,
    default_region: str = "SD",
) -> str:
    """
    Validate and normalize a phone number to E.164 format.
    National numbers default to Sudan (SD).
    """
    if not isinstance(phone, str):
        raise ValueError("Phone number must be a string.")

    value = phone.strip()

    if not value:
        raise ValueError("Phone number cannot be empty.")

    try:
        parsed = phonenumbers.parse(value, default_region)
    except phonenumbers.NumberParseException as exc:
        raise ValueError("Invalid phone number.") from exc

    if not phonenumbers.is_valid_number(parsed):
        raise ValueError("Phone number is not valid.")

    return phonenumbers.format_number(
        parsed,
        PhoneNumberFormat.E164,
    )


def normalize_login_identifier(identifier: str) -> tuple[str, str]:
    """
    Normalize a login identifier.

    Returns:
        ("email", normalized_email)
        or
        ("phone", normalized_phone)
    """
    if not isinstance(identifier, str):
        raise ValueError("Login identifier must be a string.")

    value = identifier.strip()

    if not value:
        raise ValueError("Login identifier cannot be empty.")

    if "@" in value:
        return "email", normalize_email(value)

    return "phone", normalize_phone(value)
