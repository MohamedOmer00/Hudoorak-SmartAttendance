from __future__ import annotations

import unittest

from argon2 import PasswordHasher, Type

from tools.argon2id_benchmark import (
    percentile,
    validate_cgroup_memory_headroom,
    validate_memory_budget,
    validate_profile,
)


class Argon2idBenchmarkToolTests(unittest.TestCase):
    def test_accepts_primary_owasp_candidate(self) -> None:
        validate_profile(19_456, 2, 1)

    def test_accepts_higher_memory_candidate(self) -> None:
        validate_profile(47_104, 1, 1)

    def test_rejects_below_floor_candidate(self) -> None:
        with self.assertRaises(ValueError):
            validate_profile(12_288, 2, 1)

    def test_rejects_parallelism_outside_minimum_candidate(self) -> None:
        with self.assertRaisesRegex(ValueError, "parallelism=1"):
            validate_profile(19_456, 2, 2)

    def test_rejects_memory_cost_above_hard_ceiling(self) -> None:
        with self.assertRaises(ValueError):
            validate_profile(1_048_577, 2, 1)

    def test_rejects_excessive_memory_budget(self) -> None:
        with self.assertRaises(ValueError):
            validate_memory_budget(19_456, 4, 64)

    def test_cgroup_guard_accounts_for_existing_memory_usage(self) -> None:
        with self.assertRaisesRegex(ValueError, "current cgroup headroom"):
            validate_cgroup_memory_headroom(
                19_456,
                1,
                {
                    "memory_current_bytes": 90 * 1024 * 1024,
                    "memory_max_bytes": 100 * 1024 * 1024,
                },
            )

    def test_cgroup_guard_accepts_workload_within_remaining_headroom(self) -> None:
        validate_cgroup_memory_headroom(
            19_456,
            1,
            {
                "memory_current_bytes": 10 * 1024 * 1024,
                "memory_max_bytes": 100 * 1024 * 1024,
            },
        )

    def test_cgroup_guard_fails_closed_when_current_usage_is_unknown(self) -> None:
        with self.assertRaisesRegex(ValueError, "current usage is unavailable"):
            validate_cgroup_memory_headroom(
                19_456,
                1,
                {
                    "memory_current_bytes": None,
                    "memory_max_bytes": 100 * 1024 * 1024,
                },
            )

    def test_cgroup_guard_allows_unlimited_cgroup_memory(self) -> None:
        validate_cgroup_memory_headroom(
            19_456,
            1,
            {
                "memory_current_bytes": 10 * 1024 * 1024,
                "memory_max_bytes": None,
            },
        )

    def test_percentile_uses_nearest_rank(self) -> None:
        self.assertEqual(percentile([4, 1, 3, 2], 50), 2.0)
        self.assertEqual(percentile([4, 1, 3, 2], 95), 4.0)

    def test_password_hasher_library_is_argon2id_and_verifies(self) -> None:
        hasher = PasswordHasher(
            time_cost=2,
            memory_cost=19_456,
            parallelism=1,
            hash_len=32,
            salt_len=16,
            type=Type.ID,
        )
        encoded = hasher.hash("synthetic-benchmark-secret-only")
        self.assertTrue(encoded.startswith("$argon2id$"))
        self.assertTrue(hasher.verify(encoded, "synthetic-benchmark-secret-only"))


if __name__ == "__main__":
    unittest.main()
