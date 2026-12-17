"""Strict domain-reference to SQL identifier mapping helpers."""
from __future__ import annotations

import re
from uuid import UUID

from backend.modules.identity.domain.errors import ValidationFailed
from backend.modules.identity.domain.value_objects import OpaqueReference

_INTEGER_REFERENCE = re.compile(r"[1-9][0-9]*\Z", re.ASCII)
_MAX_POSTGRES_INTEGER = 2_147_483_647


def parse_uuid_reference(reference: OpaqueReference | str) -> UUID:
    raw = reference.value if isinstance(reference, OpaqueReference) else reference
    if not isinstance(raw, str):
        raise ValidationFailed("UUID reference must be a canonical string.")
    try:
        parsed = UUID(raw)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationFailed("UUID reference is invalid.") from exc
    if str(parsed) != raw:
        raise ValidationFailed("UUID reference must use canonical lowercase UUID form.")
    return parsed


def parse_positive_integer_reference(reference: OpaqueReference | str) -> int:
    raw = reference.value if isinstance(reference, OpaqueReference) else reference
    if not isinstance(raw, str) or not _INTEGER_REFERENCE.fullmatch(raw):
        raise ValidationFailed("Integer reference must be canonical positive ASCII decimal.")
    value = int(raw)
    if value > _MAX_POSTGRES_INTEGER:
        raise ValidationFailed("Integer reference exceeds PostgreSQL INTEGER range.")
    return value


def uuid_reference(value: UUID) -> OpaqueReference:
    if not isinstance(value, UUID):
        raise ValidationFailed("Database UUID value is invalid.")
    return OpaqueReference(str(value))


def integer_reference(value: int) -> OpaqueReference:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationFailed("Database INTEGER value is invalid.")
    if value <= 0 or value > _MAX_POSTGRES_INTEGER:
        raise ValidationFailed("Database INTEGER value is outside the supported range.")
    return OpaqueReference(str(value))
