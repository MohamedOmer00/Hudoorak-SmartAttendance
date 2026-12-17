from __future__ import annotations

import concurrent.futures
import threading
import unittest
from unittest.mock import patch

from argon2 import PasswordHasher, Type

from backend.modules.identity.domain.value_objects import PasswordHash
from backend.modules.identity.infrastructure.argon2_password_hasher import (
    Argon2idPasswordHasher,
    Argon2idPasswordHasherConfig,
    PasswordHashingCapacityExceeded,
    PasswordHashingUnavailable,
)
from backend.modules.identity.ports.contracts import PasswordHasherPort


def config(**overrides) -> Argon2idPasswordHasherConfig:
    values = {
        "memory_cost_kib": 19_456,
        "time_cost": 2,
        "parallelism": 1,
        "salt_len": 16,
        "hash_len": 32,
        "max_verify_memory_cost_kib": 65_536,
        "max_verify_time_cost": 4,
        "max_verify_parallelism": 4,
        "max_verify_salt_len": 64,
        "max_verify_hash_len": 64,
        "max_encoded_hash_length": 512,
        "max_concurrent_operations": 2,
        "concurrent_memory_budget_kib": 131_072,
        "capacity_wait_seconds": 0.05,
        "profile_id": "test-argon2id-minimum-candidate",
        "config_version": 1,
    }
    values.update(overrides)
    return Argon2idPasswordHasherConfig(**values)


class Argon2idConfigurationTests(unittest.TestCase):
    def test_configuration_is_immutable(self) -> None:
        settings = config()
        with self.assertRaises((AttributeError, TypeError)):
            settings.memory_cost_kib = 1  # type: ignore[misc]

    def test_requires_owasp_minimum_memory(self) -> None:
        with self.assertRaises(ValueError):
            config(memory_cost_kib=19_455)

    def test_requires_owasp_minimum_time_cost(self) -> None:
        with self.assertRaises(ValueError):
            config(time_cost=1)

    def test_accepts_owasp_higher_memory_alternate_profile(self) -> None:
        settings = config(
            memory_cost_kib=47_104,
            time_cost=1,
            max_verify_memory_cost_kib=65_536,
        )
        self.assertEqual(settings.memory_cost_kib, 47_104)
        self.assertEqual(settings.time_cost, 1)

    def test_rejects_new_hash_profile_parallelism_above_one(self) -> None:
        with self.assertRaisesRegex(ValueError, "parallelism=1"):
            config(parallelism=2)

    def test_rejects_bool_instead_of_integer(self) -> None:
        with self.assertRaises(ValueError):
            config(parallelism=True)

    def test_rejects_verification_memory_ceiling_above_hard_cap(self) -> None:
        with self.assertRaises(ValueError):
            config(max_verify_memory_cost_kib=1_048_577)

    def test_rejects_concurrency_memory_budget_underallocation(self) -> None:
        with self.assertRaises(ValueError):
            config(concurrent_memory_budget_kib=131_071)

    def test_rejects_invalid_capacity_wait(self) -> None:
        with self.assertRaises(ValueError):
            config(capacity_wait_seconds=0)
        with self.assertRaises(ValueError):
            config(capacity_wait_seconds=31)

    def test_requires_valid_profile_identifier(self) -> None:
        with self.assertRaises(ValueError):
            config(profile_id="")
        with self.assertRaises(ValueError):
            config(profile_id=" profile with spaces ")

    def test_rejects_encoded_hash_limit_shorter_than_its_own_profile(self) -> None:
        with self.assertRaises(ValueError):
            config(max_encoded_hash_length=64)


class Argon2idPasswordHasherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.adapter = Argon2idPasswordHasher(config())

    def test_adapter_satisfies_existing_port(self) -> None:
        self.assertIsInstance(self.adapter, PasswordHasherPort)

    def test_hash_uses_argon2id_and_verifies_exact_input(self) -> None:
        secret = "synthetic test secret — keep exact whitespace "
        encoded = self.adapter.hash(secret)
        self.assertTrue(encoded.value.startswith("$argon2id$v=19$"))
        self.assertTrue(self.adapter.verify(secret, encoded))
        self.assertFalse(self.adapter.verify(secret.strip(), encoded))

    def test_hashes_use_independent_random_salts(self) -> None:
        first = self.adapter.hash("same synthetic password")
        second = self.adapter.hash("same synthetic password")
        self.assertNotEqual(first.value, second.value)
        self.assertTrue(self.adapter.verify("same synthetic password", first))
        self.assertTrue(self.adapter.verify("same synthetic password", second))

    def test_password_is_not_unicode_normalized(self) -> None:
        composed = self.adapter.hash("\u00e9")
        self.assertFalse(self.adapter.verify("e\u0301", composed))

    def test_password_hash_is_hidden_from_repr(self) -> None:
        encoded = self.adapter.hash("repr test synthetic secret")
        self.assertNotIn(encoded.value, repr(encoded))

    def test_wrong_password_returns_false(self) -> None:
        encoded = self.adapter.hash("correct synthetic password")
        self.assertFalse(self.adapter.verify("incorrect synthetic password", encoded))

    def test_malformed_hash_is_rejected_before_argon_verify(self) -> None:
        malformed = PasswordHash("not-an-argon2-hash")
        with patch.object(self.adapter, "_verify_encoded") as verify:
            self.assertFalse(self.adapter.verify("irrelevant", malformed))
            verify.assert_not_called()

    def test_excessive_memory_parameter_is_rejected_before_argon_verify(self) -> None:
        encoded = self.adapter.hash("synthetic bounded-parameter test")
        forged = PasswordHash(encoded.value.replace("m=19456", "m=999999"))
        with patch.object(self.adapter, "_verify_encoded") as verify:
            self.assertFalse(self.adapter.verify("synthetic bounded-parameter test", forged))
            verify.assert_not_called()

    def test_excessive_time_parameter_is_rejected_before_argon_verify(self) -> None:
        encoded = self.adapter.hash("synthetic excessive time test")
        forged = PasswordHash(encoded.value.replace("t=2", "t=5"))
        with patch.object(self.adapter, "_verify_encoded") as verify:
            self.assertFalse(self.adapter.verify("synthetic excessive time test", forged))
            verify.assert_not_called()

    def test_excessive_parallelism_parameter_is_rejected_before_argon_verify(self) -> None:
        encoded = self.adapter.hash("synthetic excessive parallelism test")
        forged = PasswordHash(encoded.value.replace("p=1", "p=5"))
        with patch.object(self.adapter, "_verify_encoded") as verify:
            self.assertFalse(
                self.adapter.verify("synthetic excessive parallelism test", forged)
            )
            verify.assert_not_called()

    def test_invalid_base64_phc_field_is_rejected_before_argon_verify(self) -> None:
        encoded = self.adapter.hash("synthetic invalid base64 test")
        fields = encoded.value.split("$")
        fields[-1] = "!" + fields[-1][1:]
        forged = PasswordHash("$".join(fields))
        with patch.object(self.adapter, "_verify_encoded") as verify:
            self.assertFalse(self.adapter.verify("synthetic invalid base64 test", forged))
            verify.assert_not_called()

    def test_non_argon2id_hash_is_rejected_and_needs_rehash(self) -> None:
        legacy_i = PasswordHasher(
            time_cost=2,
            memory_cost=19_456,
            parallelism=1,
            hash_len=32,
            salt_len=16,
            type=Type.I,
        ).hash("synthetic legacy hash")
        wrapped = PasswordHash(legacy_i)
        self.assertFalse(self.adapter.verify("synthetic legacy hash", wrapped))
        self.assertTrue(self.adapter.needs_rehash(wrapped))

    def test_lower_cost_argon2id_hash_can_verify_and_needs_rehash(self) -> None:
        legacy_low = PasswordHasher(
            time_cost=1,
            memory_cost=8_192,
            parallelism=1,
            hash_len=32,
            salt_len=16,
            type=Type.ID,
        ).hash("synthetic legacy low-cost hash")
        wrapped = PasswordHash(legacy_low)
        self.assertTrue(self.adapter.verify("synthetic legacy low-cost hash", wrapped))
        self.assertTrue(self.adapter.needs_rehash(wrapped))

    def test_legacy_parallelism_two_hash_verifies_but_needs_rehash(self) -> None:
        legacy_parallel = PasswordHasher(
            time_cost=2,
            memory_cost=19_456,
            parallelism=2,
            hash_len=32,
            salt_len=16,
            type=Type.ID,
        ).hash("synthetic legacy parallelism test")
        wrapped = PasswordHash(legacy_parallel)
        self.assertTrue(self.adapter.verify("synthetic legacy parallelism test", wrapped))
        self.assertTrue(self.adapter.needs_rehash(wrapped))

    def test_current_profile_does_not_need_rehash(self) -> None:
        encoded = self.adapter.hash("synthetic current profile")
        self.assertFalse(self.adapter.needs_rehash(encoded))

    def test_malformed_hash_needs_rehash(self) -> None:
        self.assertTrue(self.adapter.needs_rehash(PasswordHash("malformed")))

    def test_capacity_limit_rejects_excess_work_and_releases_permit(self) -> None:
        single_slot = Argon2idPasswordHasher(
            config(
                max_concurrent_operations=1,
                max_verify_memory_cost_kib=19_456,
                concurrent_memory_budget_kib=19_456,
                capacity_wait_seconds=0.01,
            )
        )
        entered = threading.Event()
        release = threading.Event()

        def blocked_encode(password: str) -> str:
            entered.set()
            if not release.wait(timeout=2):
                raise RuntimeError("test synchronization timeout")
            return "$argon2id$test-encoded"

        with patch.object(single_slot, "_encode", side_effect=blocked_encode):
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                pending = executor.submit(single_slot.hash, "first synthetic password")
                self.assertTrue(entered.wait(timeout=1))
                with self.assertRaises(PasswordHashingCapacityExceeded):
                    single_slot.hash("second synthetic password")
                release.set()
                self.assertEqual(pending.result(timeout=2).value, "$argon2id$test-encoded")

    def test_verify_capacity_limit_rejects_excess_work_and_releases_permit(self) -> None:
        single_slot = Argon2idPasswordHasher(
            config(
                max_concurrent_operations=1,
                max_verify_memory_cost_kib=19_456,
                concurrent_memory_budget_kib=19_456,
                capacity_wait_seconds=0.01,
            )
        )
        encoded = single_slot.hash("synthetic verify capacity password")
        entered = threading.Event()
        release = threading.Event()

        def blocked_verify(encoded_hash: str, password: str) -> None:
            entered.set()
            if not release.wait(timeout=2):
                raise RuntimeError("test synchronization timeout")

        with patch.object(single_slot, "_verify_encoded", side_effect=blocked_verify):
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                pending = executor.submit(
                    single_slot.verify, "synthetic verify capacity password", encoded
                )
                self.assertTrue(entered.wait(timeout=1))
                with self.assertRaises(PasswordHashingCapacityExceeded):
                    single_slot.verify("synthetic verify capacity password", encoded)
                release.set()
                self.assertTrue(pending.result(timeout=2))

    def test_backend_failure_is_wrapped_without_diagnostic_leak(self) -> None:
        with patch.object(self.adapter, "_encode", side_effect=RuntimeError("secret diagnostic")):
            with self.assertRaises(PasswordHashingUnavailable) as caught:
                self.adapter.hash("sensitive synthetic password")
        self.assertNotIn("secret diagnostic", str(caught.exception))

    def test_capacity_permit_is_released_after_backend_exception(self) -> None:
        single_slot = Argon2idPasswordHasher(
            config(
                max_concurrent_operations=1,
                max_verify_memory_cost_kib=19_456,
                concurrent_memory_budget_kib=19_456,
            )
        )
        with patch.object(
            single_slot,
            "_encode",
            side_effect=[RuntimeError("synthetic failure"), "$argon2id$synthetic-result"],
        ):
            with self.assertRaises(PasswordHashingUnavailable):
                single_slot.hash("first synthetic password")
            self.assertEqual(
                single_slot.hash("second synthetic password").value,
                "$argon2id$synthetic-result",
            )


if __name__ == "__main__":
    unittest.main()
