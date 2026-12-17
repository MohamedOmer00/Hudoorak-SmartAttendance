"""Bounded Argon2id adapter for the existing identity PasswordHasherPort.

This adapter is not wired into application runtime or login routes. Reuse one
instance per worker process so the instance semaphore bounds concurrent work.
"""
from __future__ import annotations

import math
import re
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator

from argon2 import PasswordHasher, Type, extract_parameters
from argon2.exceptions import (
    HashingError,
    InvalidHashError,
    UnsupportedParametersError,
    VerificationError,
    VerifyMismatchError,
)
from argon2.low_level import ARGON2_VERSION

from backend.modules.identity.domain.value_objects import PasswordHash
from backend.modules.identity.ports.contracts import PasswordHasherPort


# OWASP minimum benchmark candidate; not a production profile selection.
_MIN_MEMORY_COST_KIB = 19_456
_MIN_TIME_COST = 2
_ALTERNATE_MIN_MEMORY_COST_KIB = 47_104  # 46 MiB
_ALTERNATE_MIN_TIME_COST = 1
_MAX_VERIFY_MEMORY_COST_KIB = 1_048_576  # 1 GiB hard ceiling per encoded hash
_MAX_VERIFY_TIME_COST = 10
_MAX_VERIFY_PARALLELISM = 16
_MAX_CONCURRENT_OPERATIONS = 32
_MAX_ENCODED_HASH_LENGTH = 1_024
_MAX_CAPACITY_WAIT_SECONDS = 30.0
_MIN_SALT_OR_HASH_LENGTH = 16
_MAX_SALT_OR_HASH_LENGTH = 64

_PHC_ARGON2ID = re.compile(
    r"\A\$argon2id\$v=(?P<version>[0-9]+)"
    r"\$m=(?P<memory>[0-9]+),t=(?P<time>[0-9]+),p=(?P<parallelism>[0-9]+)"
    r"\$(?P<salt>[A-Za-z0-9+/]+={0,2})"
    r"\$(?P<digest>[A-Za-z0-9+/]+={0,2})\Z"
)


class PasswordHashingUnavailable(RuntimeError):
    """Argon2 is unavailable or failed; do not downgrade to a weaker method."""


class PasswordHashingCapacityExceeded(PasswordHashingUnavailable):
    """The per-process Argon2 capacity limit was reached."""


@dataclass(frozen=True, slots=True)
class Argon2idPasswordHasherConfig:
    """Explicit policy and resource envelope; no production defaults are supplied."""

    memory_cost_kib: int
    time_cost: int
    parallelism: int
    salt_len: int
    hash_len: int
    max_verify_memory_cost_kib: int
    max_verify_time_cost: int
    max_verify_parallelism: int
    max_verify_salt_len: int
    max_verify_hash_len: int
    max_encoded_hash_length: int
    max_concurrent_operations: int
    concurrent_memory_budget_kib: int
    capacity_wait_seconds: float
    profile_id: str
    config_version: int

    def __post_init__(self) -> None:
        integer_fields = {
            "memory_cost_kib": self.memory_cost_kib,
            "time_cost": self.time_cost,
            "parallelism": self.parallelism,
            "salt_len": self.salt_len,
            "hash_len": self.hash_len,
            "max_verify_memory_cost_kib": self.max_verify_memory_cost_kib,
            "max_verify_time_cost": self.max_verify_time_cost,
            "max_verify_parallelism": self.max_verify_parallelism,
            "max_verify_salt_len": self.max_verify_salt_len,
            "max_verify_hash_len": self.max_verify_hash_len,
            "max_encoded_hash_length": self.max_encoded_hash_length,
            "max_concurrent_operations": self.max_concurrent_operations,
            "concurrent_memory_budget_kib": self.concurrent_memory_budget_kib,
            "config_version": self.config_version,
        }
        for name, value in integer_fields.items():
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer.")

        if self.parallelism != 1:
            raise ValueError(
                "New Argon2id hashes must use parallelism=1 to meet the documented OWASP baseline."
            )

        primary_minimum = (
            self.memory_cost_kib >= _MIN_MEMORY_COST_KIB
            and self.time_cost >= _MIN_TIME_COST
        )
        alternate_minimum = (
            self.memory_cost_kib >= _ALTERNATE_MIN_MEMORY_COST_KIB
            and self.time_cost >= _ALTERNATE_MIN_TIME_COST
        )
        if not (primary_minimum or alternate_minimum):
            raise ValueError(
                "Argon2id costs must meet at least one OWASP minimum profile: "
                "19 MiB / 2 passes or 46 MiB / 1 pass."
            )
        if self.memory_cost_kib < 8 * self.parallelism:
            raise ValueError("Memory cost must be at least 8 KiB per lane.")

        if not _MIN_SALT_OR_HASH_LENGTH <= self.salt_len <= _MAX_SALT_OR_HASH_LENGTH:
            raise ValueError("salt_len must be between 16 and 64 bytes.")
        if not _MIN_SALT_OR_HASH_LENGTH <= self.hash_len <= _MAX_SALT_OR_HASH_LENGTH:
            raise ValueError("hash_len must be between 16 and 64 bytes.")

        if (
            not isinstance(self.profile_id, str)
            or not self.profile_id
            or self.profile_id != self.profile_id.strip()
            or len(self.profile_id) > 64
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}", self.profile_id) is None
        ):
            raise ValueError("profile_id must be a non-empty, trimmed token of at most 64 characters.")

        if not self.memory_cost_kib <= self.max_verify_memory_cost_kib <= _MAX_VERIFY_MEMORY_COST_KIB:
            raise ValueError("Verification memory ceiling is invalid or exceeds 1 GiB.")
        if not self.time_cost <= self.max_verify_time_cost <= _MAX_VERIFY_TIME_COST:
            raise ValueError("Verification time ceiling is invalid or exceeds the hard limit.")
        if not self.parallelism <= self.max_verify_parallelism <= _MAX_VERIFY_PARALLELISM:
            raise ValueError("Verification parallelism ceiling is invalid or exceeds the hard limit.")
        if not self.salt_len <= self.max_verify_salt_len <= _MAX_SALT_OR_HASH_LENGTH:
            raise ValueError("Verification salt ceiling must be between the active value and 64.")
        if not self.hash_len <= self.max_verify_hash_len <= _MAX_SALT_OR_HASH_LENGTH:
            raise ValueError("Verification hash ceiling must be between the active value and 64.")
        if not 64 <= self.max_encoded_hash_length <= _MAX_ENCODED_HASH_LENGTH:
            raise ValueError("Encoded hash limit must be between 64 and 1024 characters.")

        # Ensure this verifier can accept hashes produced by this exact profile.
        # PHC base64 fields are unpadded; ceil(8*n/6) gives their encoded length.
        phc_prefix = (
            f"$argon2id$v={ARGON2_VERSION}$"
            f"m={self.memory_cost_kib},t={self.time_cost},p={self.parallelism}$"
        )
        expected_phc_length = (
            len(phc_prefix)
            + ((self.salt_len * 8 + 5) // 6)
            + 1
            + ((self.hash_len * 8 + 5) // 6)
        )
        if self.max_encoded_hash_length < expected_phc_length:
            raise ValueError(
                "Encoded hash limit is too small for the configured Argon2id profile."
            )

        if self.max_concurrent_operations > _MAX_CONCURRENT_OPERATIONS:
            raise ValueError("Per-process operation concurrency exceeds the hard ceiling.")
        # Verification accepts stored hashes up to max_verify_memory_cost_kib,
        # so the budget must cover that worst-case per-operation cost too.
        required_memory = self.max_verify_memory_cost_kib * self.max_concurrent_operations
        if self.concurrent_memory_budget_kib < required_memory:
            raise ValueError(
                "Concurrent memory budget is below the maximum accepted verification cost "
                "multiplied by concurrency."
            )

        wait = self.capacity_wait_seconds
        if (
            isinstance(wait, bool)
            or not isinstance(wait, (int, float))
            or not math.isfinite(float(wait))
            or not 0 < float(wait) <= _MAX_CAPACITY_WAIT_SECONDS
        ):
            raise ValueError("Capacity wait must be finite and between 0 and 30 seconds.")


class Argon2idPasswordHasher(PasswordHasherPort):
    """Infrastructure implementation of the existing password-hasher port."""

    def __init__(self, config: Argon2idPasswordHasherConfig) -> None:
        if not isinstance(config, Argon2idPasswordHasherConfig):
            raise TypeError("An explicit Argon2idPasswordHasherConfig is required.")
        self._config = config
        self._hasher = PasswordHasher(
            time_cost=config.time_cost,
            memory_cost=config.memory_cost_kib,
            parallelism=config.parallelism,
            hash_len=config.hash_len,
            salt_len=config.salt_len,
            type=Type.ID,
        )
        self._capacity = threading.BoundedSemaphore(config.max_concurrent_operations)

    @contextmanager
    def _operation_slot(self) -> Iterator[None]:
        acquired = self._capacity.acquire(timeout=float(self._config.capacity_wait_seconds))
        if not acquired:
            raise PasswordHashingCapacityExceeded(
                "Password hashing capacity is temporarily exhausted."
            )
        try:
            yield
        finally:
            self._capacity.release()

    @staticmethod
    def _require_password(plain_password: str) -> None:
        if not isinstance(plain_password, str):
            raise TypeError("PasswordHasherPort accepts a string password.")
        # Do not trim, normalize, case-fold, or truncate here.

    def _encode(self, plain_password: str) -> str:
        return self._hasher.hash(plain_password)

    def _verify_encoded(self, encoded_hash: str, plain_password: str) -> None:
        self._hasher.verify(encoded_hash, plain_password)

    def hash(self, plain_password: str) -> PasswordHash:
        self._require_password(plain_password)
        try:
            with self._operation_slot():
                encoded = self._encode(plain_password)
        except PasswordHashingUnavailable:
            raise
        except (HashingError, UnsupportedParametersError, MemoryError, OSError):
            raise PasswordHashingUnavailable("Password hashing is unavailable.") from None
        except Exception:
            raise PasswordHashingUnavailable("Password hashing failed.") from None
        if not isinstance(encoded, str) or not encoded:
            raise PasswordHashingUnavailable("Password hashing returned an invalid result.")
        return PasswordHash(encoded)

    def _bounded_parameters(self, password_hash: PasswordHash):
        if not isinstance(password_hash, PasswordHash):
            return None
        encoded = password_hash.value
        if (
            not isinstance(encoded, str)
            or not encoded
            or len(encoded) > self._config.max_encoded_hash_length
        ):
            return None
        match = _PHC_ARGON2ID.fullmatch(encoded)
        if match is None:
            return None
        try:
            version = int(match.group("version"))
            memory = int(match.group("memory"))
            time_cost = int(match.group("time"))
            parallelism = int(match.group("parallelism"))
            if version != ARGON2_VERSION:
                return None
            if not 1 <= memory <= self._config.max_verify_memory_cost_kib:
                return None
            if not 1 <= time_cost <= self._config.max_verify_time_cost:
                return None
            if not 1 <= parallelism <= self._config.max_verify_parallelism:
                return None
            if memory < 8 * parallelism:
                return None
            parameters = extract_parameters(encoded)
        except (
            InvalidHashError,
            UnsupportedParametersError,
            ValueError,
            TypeError,
            OverflowError,
        ):
            return None

        if (
            parameters.type is not Type.ID
            or parameters.version != ARGON2_VERSION
            or parameters.memory_cost != memory
            or parameters.time_cost != time_cost
            or parameters.parallelism != parallelism
            or not _MIN_SALT_OR_HASH_LENGTH <= parameters.salt_len <= self._config.max_verify_salt_len
            or not _MIN_SALT_OR_HASH_LENGTH <= parameters.hash_len <= self._config.max_verify_hash_len
        ):
            return None
        return parameters

    def verify(self, plain_password: str, password_hash: PasswordHash) -> bool:
        self._require_password(plain_password)
        if self._bounded_parameters(password_hash) is None:
            return False
        try:
            with self._operation_slot():
                self._verify_encoded(password_hash.value, plain_password)
            return True
        except VerifyMismatchError:
            return False
        except (InvalidHashError, UnsupportedParametersError, ValueError, TypeError):
            return False
        except PasswordHashingUnavailable:
            raise
        except (VerificationError, MemoryError, OSError):
            raise PasswordHashingUnavailable("Password verification is unavailable.") from None
        except Exception:
            raise PasswordHashingUnavailable("Password verification failed.") from None

    def needs_rehash(self, password_hash: PasswordHash) -> bool:
        if self._bounded_parameters(password_hash) is None:
            return True
        try:
            return self._hasher.check_needs_rehash(password_hash.value)
        except (InvalidHashError, UnsupportedParametersError, ValueError, TypeError):
            return True
        except VerificationError:
            raise PasswordHashingUnavailable("Password hash inspection failed.") from None
