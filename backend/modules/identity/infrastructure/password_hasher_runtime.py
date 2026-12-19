"""Explicit environment-backed Argon2id policy; never silently select production costs."""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Mapping

from backend.modules.identity.infrastructure.argon2_password_hasher import (
    Argon2idPasswordHasher,
    Argon2idPasswordHasherConfig,
)


_REQUIRED_INTEGER_SETTINGS = {
    "memory_cost_kib": "HUDOORAK_ARGON2_MEMORY_COST_KIB",
    "time_cost": "HUDOORAK_ARGON2_TIME_COST",
    "parallelism": "HUDOORAK_ARGON2_PARALLELISM",
    "salt_len": "HUDOORAK_ARGON2_SALT_LEN",
    "hash_len": "HUDOORAK_ARGON2_HASH_LEN",
    "max_verify_memory_cost_kib": "HUDOORAK_ARGON2_MAX_VERIFY_MEMORY_COST_KIB",
    "max_verify_time_cost": "HUDOORAK_ARGON2_MAX_VERIFY_TIME_COST",
    "max_verify_parallelism": "HUDOORAK_ARGON2_MAX_VERIFY_PARALLELISM",
    "max_verify_salt_len": "HUDOORAK_ARGON2_MAX_VERIFY_SALT_LEN",
    "max_verify_hash_len": "HUDOORAK_ARGON2_MAX_VERIFY_HASH_LEN",
    "max_encoded_hash_length": "HUDOORAK_ARGON2_MAX_ENCODED_HASH_LENGTH",
    "max_concurrent_operations": "HUDOORAK_ARGON2_MAX_CONCURRENT_OPERATIONS",
    "concurrent_memory_budget_kib": "HUDOORAK_ARGON2_CONCURRENT_MEMORY_BUDGET_KIB",
    "config_version": "HUDOORAK_ARGON2_CONFIG_VERSION",
}


def build_argon2id_password_hasher(
    environ: Mapping[str, str] | None = None,
) -> Argon2idPasswordHasher:
    """Build only from a complete, explicitly approved resource profile."""
    source = os.environ if environ is None else environ
    missing = [name for name in _REQUIRED_INTEGER_SETTINGS.values() if not source.get(name)]
    for name in ("HUDOORAK_ARGON2_CAPACITY_WAIT_SECONDS", "HUDOORAK_ARGON2_PROFILE_ID"):
        if not source.get(name):
            missing.append(name)
    if missing:
        raise RuntimeError(
            "Argon2id password authentication is not configured; missing explicit settings: "
            + ", ".join(sorted(missing))
        )

    try:
        values = {
            field: int(source[environment_name])
            for field, environment_name in _REQUIRED_INTEGER_SETTINGS.items()
        }
        values["capacity_wait_seconds"] = float(source["HUDOORAK_ARGON2_CAPACITY_WAIT_SECONDS"])
        values["profile_id"] = source["HUDOORAK_ARGON2_PROFILE_ID"]
        config = Argon2idPasswordHasherConfig(**values)
    except (TypeError, ValueError, OverflowError):
        raise RuntimeError("Argon2id password authentication configuration is invalid.") from None
    return Argon2idPasswordHasher(config)


@lru_cache(maxsize=1)
def get_process_password_hasher() -> Argon2idPasswordHasher:
    """One semaphore per worker process bounds concurrent Argon2 memory use."""
    return build_argon2id_password_hasher()
