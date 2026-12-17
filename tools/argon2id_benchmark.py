"""Opt-in Argon2id benchmark harness for an explicitly approved target host.

This tool uses synthetic secrets only. It does not select or configure production
password-hashing parameters and must not be run against live user credentials.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import platform
import secrets
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Sequence

from argon2 import PasswordHasher, Type


# OWASP benchmark candidates documented by HUD-BE-04.24. Lower-memory profiles
# require a separately reviewed exception and are deliberately rejected here.
_PRIMARY_FLOOR = (19_456, 2)  # KiB, passes
_HIGHER_MEMORY_FLOOR = (47_104, 1)  # KiB, passes
_MAX_CONCURRENCY = 32
_MAX_MEMORY_COST_KIB = 1_048_576  # 1 GiB per operation hard ceiling
_MAX_SAMPLES_PER_WORKER = 2_000


def percentile(values: Sequence[float], percentile_value: float) -> float:
    """Return nearest-rank percentile; inputs are milliseconds or seconds."""
    if not values:
        raise ValueError("Cannot calculate a percentile from no measurements.")
    if not 0 < percentile_value <= 100:
        raise ValueError("Percentile must be greater than 0 and at most 100.")
    ordered = sorted(values)
    index = max(0, math.ceil((percentile_value / 100) * len(ordered)) - 1)
    return float(ordered[index])


def validate_profile(memory_cost_kib: int, time_cost: int, parallelism: int) -> None:
    """Reject candidates below one of the reviewed OWASP minimum profiles."""
    for name, value in (
        ("memory_cost_kib", memory_cost_kib),
        ("time_cost", time_cost),
        ("parallelism", parallelism),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer.")
    if memory_cost_kib > _MAX_MEMORY_COST_KIB:
        raise ValueError("memory_cost_kib exceeds the 1 GiB per-operation hard ceiling.")
    if parallelism != 1:
        raise ValueError("The documented OWASP benchmark candidates require parallelism=1.")
    if memory_cost_kib < 8 * parallelism:
        raise ValueError("memory_cost_kib must be at least 8 KiB per lane.")
    primary = memory_cost_kib >= _PRIMARY_FLOOR[0] and time_cost >= _PRIMARY_FLOOR[1]
    higher_memory = (
        memory_cost_kib >= _HIGHER_MEMORY_FLOOR[0]
        and time_cost >= _HIGHER_MEMORY_FLOOR[1]
    )
    if not (primary or higher_memory):
        raise ValueError(
            "Profile is below the benchmark floors: use at least 19 MiB / 2 passes, "
            "or 46 MiB / 1 pass. Lower profiles require a separately reviewed exception."
        )


def validate_memory_budget(
    memory_cost_kib: int, concurrency: int, memory_budget_mib: int
) -> None:
    if isinstance(concurrency, bool) or not isinstance(concurrency, int):
        raise ValueError("concurrency must be an integer.")
    if not 1 <= concurrency <= _MAX_CONCURRENCY:
        raise ValueError(f"concurrency must be between 1 and {_MAX_CONCURRENCY}.")
    if isinstance(memory_budget_mib, bool) or not isinstance(memory_budget_mib, int):
        raise ValueError("memory_budget_mib must be an integer.")
    if memory_budget_mib < 1:
        raise ValueError("memory_budget_mib must be positive.")
    if isinstance(memory_cost_kib, bool) or not isinstance(memory_cost_kib, int) or memory_cost_kib < 1:
        raise ValueError("memory_cost_kib must be a positive integer.")
    if memory_cost_kib > _MAX_MEMORY_COST_KIB:
        raise ValueError("memory_cost_kib exceeds the 1 GiB per-operation hard ceiling.")
    estimated_kib = memory_cost_kib * concurrency
    budget_kib = memory_budget_mib * 1024
    if estimated_kib > budget_kib:
        raise ValueError(
            "Requested Argon2 memory estimate exceeds the explicit benchmark budget: "
            f"{estimated_kib / 1024:.1f} MiB > {memory_budget_mib} MiB."
        )


def validate_cgroup_memory_headroom(
    memory_cost_kib: int,
    concurrency: int,
    cgroup_snapshot: dict[str, int | None],
) -> None:
    """Reject a run that would exceed the current finite cgroup memory limit."""
    if isinstance(memory_cost_kib, bool) or not isinstance(memory_cost_kib, int) or memory_cost_kib < 1:
        raise ValueError("memory_cost_kib must be a positive integer.")
    if isinstance(concurrency, bool) or not isinstance(concurrency, int):
        raise ValueError("concurrency must be an integer.")
    if not 1 <= concurrency <= _MAX_CONCURRENCY:
        raise ValueError(f"concurrency must be between 1 and {_MAX_CONCURRENCY}.")
    if not isinstance(cgroup_snapshot, dict):
        raise ValueError("cgroup_snapshot must be a dictionary.")

    limit = cgroup_snapshot.get("memory_max_bytes")
    current = cgroup_snapshot.get("memory_current_bytes")
    if limit is None:
        return
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        raise ValueError("Detected cgroup memory limit is invalid.")
    if isinstance(current, bool) or not isinstance(current, int) or current < 0:
        raise ValueError(
            "Cannot verify cgroup memory headroom because current usage is unavailable."
        )
    if current > limit:
        raise ValueError("Current cgroup memory usage already exceeds its configured limit.")

    estimated_argon_bytes = memory_cost_kib * concurrency * 1024
    projected_usage = current + estimated_argon_bytes
    if projected_usage > limit:
        available_mib = max(0, limit - current) / (1024 * 1024)
        required_mib = estimated_argon_bytes / (1024 * 1024)
        raise ValueError(
            "Estimated Argon2 working memory exceeds current cgroup headroom: "
            f"{required_mib:.1f} MiB required, {available_mib:.1f} MiB available."
        )


def _package_version(package: str) -> str | None:
    try:
        return version(package)
    except PackageNotFoundError:
        return None


def _read_int(path: Path) -> int | None:
    try:
        value = path.read_text(encoding="ascii").strip()
        if value == "max":
            return None
        return int(value)
    except (OSError, ValueError):
        return None


def _cgroup_snapshot() -> dict[str, int | None]:
    """Read common cgroup-v2 counters; absent files are reported as null."""
    root = Path("/sys/fs/cgroup")
    cpu_usage: int | None = None
    try:
        for line in (root / "cpu.stat").read_text(encoding="ascii").splitlines():
            key, _, value = line.partition(" ")
            if key == "usage_usec":
                cpu_usage = int(value)
                break
    except (OSError, ValueError):
        pass
    return {
        "memory_current_bytes": _read_int(root / "memory.current"),
        "memory_max_bytes": _read_int(root / "memory.max"),
        "memory_peak_bytes": _read_int(root / "memory.peak"),
        "cpu_usage_usec": cpu_usage,
    }


def _host_snapshot() -> dict[str, Any]:
    cpu_model: str | None = None
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition(":")
            if separator and key.strip().lower() in {"model name", "hardware"}:
                cpu_model = value.strip()
                break
    except OSError:
        pass

    cpu_quota: int | str | None = None
    cpu_period: int | None = None
    try:
        fields = Path("/sys/fs/cgroup/cpu.max").read_text(encoding="ascii").strip().split()
        if len(fields) == 2:
            cpu_quota = fields[0] if fields[0] == "max" else int(fields[0])
            cpu_period = int(fields[1])
    except (OSError, ValueError):
        pass

    try:
        effective_cpu_set = Path(
            "/sys/fs/cgroup/cpuset.cpus.effective"
        ).read_text(encoding="ascii").strip()
    except OSError:
        effective_cpu_set = None

    return {
        "cpu_model": cpu_model or platform.processor() or None,
        "logical_cpu_count_visible_to_process": os.cpu_count(),
        "cgroup_cpu_quota_usec": cpu_quota,
        "cgroup_cpu_period_usec": cpu_period,
        "cgroup_cpuset_cpus_effective": effective_cpu_set,
    }


def _process_peak_rss_kib() -> int | None:
    try:
        import resource

        value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # Linux reports KiB; macOS reports bytes. Target benchmark OS is Linux.
        return int(value if sys.platform.startswith("linux") else value / 1024)
    except (ImportError, OSError, ValueError):
        return None


def _worker(
    worker_number: int,
    barrier: threading.Barrier,
    *,
    memory_cost_kib: int,
    time_cost: int,
    parallelism: int,
    warmups: int,
    samples: int,
) -> dict[str, list[float]]:
    hasher = PasswordHasher(
        time_cost=time_cost,
        memory_cost=memory_cost_kib,
        parallelism=parallelism,
        hash_len=32,
        salt_len=16,
        type=Type.ID,
    )
    # A new random synthetic secret is generated per worker and never emitted.
    synthetic_secret = secrets.token_urlsafe(32)
    for _ in range(warmups):
        encoded = hasher.hash(synthetic_secret)
        if not hasher.verify(encoded, synthetic_secret):
            raise RuntimeError("Argon2id warm-up verification failed.")

    barrier.wait(timeout=60)
    hash_ms: list[float] = []
    verify_ms: list[float] = []
    for _ in range(samples):
        started = time.perf_counter()
        encoded = hasher.hash(synthetic_secret)
        hash_ms.append((time.perf_counter() - started) * 1000)

        started = time.perf_counter()
        verified = hasher.verify(encoded, synthetic_secret)
        verify_ms.append((time.perf_counter() - started) * 1000)
        if not verified:
            raise RuntimeError(f"Argon2id verification failed for worker {worker_number}.")
    return {"hash_ms": hash_ms, "verify_ms": verify_ms}


def run_benchmark(
    *,
    environment_label: str,
    memory_cost_kib: int,
    time_cost: int,
    parallelism: int,
    concurrency: int,
    samples: int,
    warmups: int,
    memory_budget_mib: int,
) -> dict[str, Any]:
    validate_profile(memory_cost_kib, time_cost, parallelism)
    validate_memory_budget(memory_cost_kib, concurrency, memory_budget_mib)
    if not isinstance(environment_label, str) or not environment_label.strip():
        raise ValueError("environment_label must be a non-empty operator-supplied label.")
    if len(environment_label) > 128:
        raise ValueError("environment_label must be at most 128 characters.")
    if (
        isinstance(samples, bool)
        or not isinstance(samples, int)
        or not 1 <= samples <= _MAX_SAMPLES_PER_WORKER
    ):
        raise ValueError(f"samples must be between 1 and {_MAX_SAMPLES_PER_WORKER}.")
    if isinstance(warmups, bool) or not isinstance(warmups, int) or not 0 <= warmups <= 20:
        raise ValueError("warmups must be between 0 and 20.")

    before_cgroup = _cgroup_snapshot()
    validate_cgroup_memory_headroom(memory_cost_kib, concurrency, before_cgroup)
    started_at = datetime.now(timezone.utc).isoformat()
    barrier = threading.Barrier(concurrency)
    started = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [
            pool.submit(
                _worker,
                worker,
                barrier,
                memory_cost_kib=memory_cost_kib,
                time_cost=time_cost,
                parallelism=parallelism,
                warmups=warmups,
                samples=samples,
            )
            for worker in range(concurrency)
        ]
        results = [future.result() for future in futures]
    elapsed_seconds = time.perf_counter() - started

    hash_values = [value for result in results for value in result["hash_ms"]]
    verify_values = [value for result in results for value in result["verify_ms"]]
    all_values = hash_values + verify_values
    total_operations = len(all_values)
    elapsed_safe = max(elapsed_seconds, 1e-9)
    return {
        "schema_version": 1,
        "benchmark_id": str(uuid.uuid4()),
        "started_at_utc": started_at,
        "environment_label": environment_label.strip(),
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "machine": platform.machine(),
            "host_snapshot": _host_snapshot(),
            "argon2_cffi": _package_version("argon2-cffi"),
            "argon2_cffi_bindings": _package_version("argon2-cffi-bindings"),
            "cffi": _package_version("cffi"),
        },
        "profile": {
            "algorithm": "argon2id",
            "memory_cost_kib": memory_cost_kib,
            "time_cost": time_cost,
            "parallelism": parallelism,
            "hash_length_bytes": 32,
            "salt_length_bytes": 16,
        },
        "load": {
            "concurrency": concurrency,
            "warmups_per_worker": warmups,
            "samples_per_worker": samples,
            "estimated_argon_memory_mib": round(memory_cost_kib * concurrency / 1024, 2),
            "operator_supplied_memory_budget_mib": memory_budget_mib,
            "measured_hash_and_verify_operations": total_operations,
            "elapsed_seconds": round(elapsed_seconds, 4),
            "operations_per_second": round(total_operations / elapsed_safe, 3),
        },
        "latency_ms": {
            "hash": {
                "p50": round(percentile(hash_values, 50), 3),
                "p95": round(percentile(hash_values, 95), 3),
                "p99": round(percentile(hash_values, 99), 3),
            },
            "verify": {
                "p50": round(percentile(verify_values, 50), 3),
                "p95": round(percentile(verify_values, 95), 3),
                "p99": round(percentile(verify_values, 99), 3),
            },
            "combined": {
                "p50": round(percentile(all_values, 50), 3),
                "p95": round(percentile(all_values, 95), 3),
                "p99": round(percentile(all_values, 99), 3),
            },
        },
        "resource_observation": {
            "process_peak_rss_kib": _process_peak_rss_kib(),
            "cgroup_v2_before": before_cgroup,
            "cgroup_v2_after": _cgroup_snapshot(),
        },
        "limitations": [
            "This is a benchmark observation, not security approval or production parameter selection.",
            "The process-level estimate excludes other workers and co-located services.",
            "Run inside the intended application resource limits with representative competing workloads.",
            "The environment label is operator-supplied and is not hardware attestation.",
        ],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Opt-in Argon2id benchmark using synthetic secrets only."
    )
    parser.add_argument("--environment-label", required=True)
    parser.add_argument("--memory-cost-kib", required=True, type=int)
    parser.add_argument("--time-cost", required=True, type=int)
    parser.add_argument("--parallelism", required=True, type=int)
    parser.add_argument("--concurrency", required=True, type=int)
    parser.add_argument("--samples", required=True, type=int)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--memory-budget-mib", required=True, type=int)
    parser.add_argument(
        "--output",
        type=Path,
        help="New JSON output file; existing files are not overwritten.",
    )
    parser.add_argument(
        "--acknowledge-resource-use",
        action="store_true",
        help="Required acknowledgement that the run consumes the stated CPU and memory budget.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.acknowledge_resource_use:
        parser.error(
            "--acknowledge-resource-use is required before expensive Argon2 work can run."
        )
    try:
        report = run_benchmark(
            environment_label=args.environment_label,
            memory_cost_kib=args.memory_cost_kib,
            time_cost=args.time_cost,
            parallelism=args.parallelism,
            concurrency=args.concurrency,
            samples=args.samples,
            warmups=args.warmups,
            memory_budget_mib=args.memory_budget_mib,
        )
        rendered = json.dumps(report, indent=2, sort_keys=True)
        if args.output:
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(rendered + "\n")
        else:
            print(rendered)
        return 0
    except (ValueError, OSError, RuntimeError, concurrent.futures.BrokenExecutor) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
