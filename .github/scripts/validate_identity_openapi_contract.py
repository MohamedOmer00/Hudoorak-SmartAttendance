#!/usr/bin/env python3
"""Strict structural checks for Hudoorak's accepted identity OpenAPI contract.

This script validates the contract document only. It does not test or implement
runtime authentication, authorization, persistence, or security controls.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import yaml
from openapi_spec_validator import validate_spec


EXPECTED_OPERATION_COUNT = 34
EXPECTED_INTERFACE_IDS = {
    *(f"IF-AUTH-{number:03d}" for number in range(1, 10)),
    *(f"IF-IDENTITY-{number:03d}" for number in range(1, 6)),
    "IF-USER-001",
    "IF-USER-002",
    "IF-MEM-001",
    "IF-MEM-002-PROPOSAL",
    *(f"IF-RBAC-{number:03d}" for number in range(1, 5)),
}
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head", "trace"}


class DuplicateKeyError(ValueError):
    """Raised when a YAML mapping declares the same key more than once."""


class UniqueKeyLoader(yaml.SafeLoader):
    """Safe YAML loader that rejects duplicate mapping keys."""


def _construct_unique_mapping(
    loader: UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            already_present = key in mapping
        except TypeError as exc:
            raise DuplicateKeyError(
                f"unhashable mapping key at line {key_node.start_mark.line + 1}"
            ) from exc
        if already_present:
            line = key_node.start_mark.line + 1
            raise DuplicateKeyError(f"duplicate YAML key {key!r} at line {line}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def fail(message: str) -> None:
    raise ValueError(message)


def main() -> int:
    contract_path = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else Path("docs/backend/identity/hudoorak-identity-v1.openapi.yaml")
    )
    if not contract_path.is_file():
        fail(f"OpenAPI contract not found: {contract_path}")

    try:
        with contract_path.open("r", encoding="utf-8") as contract_file:
            spec = yaml.load(contract_file, Loader=UniqueKeyLoader)
    except DuplicateKeyError as exc:
        fail(f"YAML duplicate-key check failed: {exc}")
    except yaml.YAMLError as exc:
        fail(f"YAML parsing failed: {exc}")

    if not isinstance(spec, dict):
        fail("OpenAPI document root must be a YAML mapping.")
    if not str(spec.get("openapi", "")).startswith("3.1."):
        fail("The identity contract must declare OpenAPI 3.1.x.")

    paths = spec.get("paths")
    if not isinstance(paths, dict):
        fail("OpenAPI paths must be a mapping.")

    operation_ids: list[str] = []
    interface_ids: set[str] = set()
    operations: list[tuple[str, str, dict[str, Any]]] = []

    for route, path_item in paths.items():
        if not isinstance(path_item, dict):
            fail(f"Path item for {route!r} must be a mapping.")
        for method, operation in path_item.items():
            if str(method).lower() not in HTTP_METHODS:
                continue
            if not isinstance(operation, dict):
                fail(f"Operation {method.upper()} {route} must be a mapping.")

            operation_id = operation.get("operationId")
            if not isinstance(operation_id, str) or not operation_id.strip():
                fail(f"Operation {method.upper()} {route} is missing operationId.")
            operation_ids.append(operation_id)

            interface_id = operation.get("x-logical-interface-id")
            if not isinstance(interface_id, str) or not interface_id.strip():
                fail(f"{operation_id} is missing x-logical-interface-id.")
            interface_ids.add(interface_id)

            requirement_ids = operation.get("x-requirement-ids")
            if not isinstance(requirement_ids, list) or not requirement_ids:
                fail(f"{operation_id} is missing non-empty x-requirement-ids.")
            if any(not isinstance(item, str) or not item.strip() for item in requirement_ids):
                fail(f"{operation_id} contains an invalid x-requirement-ids entry.")

            parameters = operation.get("parameters", [])
            if not isinstance(parameters, list):
                fail(f"{operation_id} parameters must be an array.")
            parameter_refs = {
                item.get("$ref")
                for item in parameters
                if isinstance(item, dict) and isinstance(item.get("$ref"), str)
            }

            if operation.get("x-idempotency") == "required":
                if not any(ref.endswith("/parameters/IdempotencyKey") for ref in parameter_refs):
                    fail(f"{operation_id} requires idempotency but lacks IdempotencyKey.")

            if operation.get("x-csrf-protection") == "required":
                if not any(ref.endswith("/parameters/CsrfToken") for ref in parameter_refs):
                    fail(f"{operation_id} requires CSRF but lacks CsrfToken.")

            operations.append((str(route), str(method).upper(), operation))

    duplicates = sorted({item for item in operation_ids if operation_ids.count(item) > 1})
    if duplicates:
        fail(f"Duplicate operationId values: {', '.join(duplicates)}")

    if len(operation_ids) != EXPECTED_OPERATION_COUNT:
        fail(
            f"Expected {EXPECTED_OPERATION_COUNT} operations in the reviewed baseline; "
            f"found {len(operation_ids)}. Update this gate only with an approved contract change."
        )

    missing_interfaces = sorted(EXPECTED_INTERFACE_IDS - interface_ids)
    unexpected_interfaces = sorted(interface_ids - EXPECTED_INTERFACE_IDS)
    if missing_interfaces:
        fail(f"Missing logical interface IDs: {', '.join(missing_interfaces)}")
    if unexpected_interfaces:
        fail(f"Unreviewed logical interface IDs: {', '.join(unexpected_interfaces)}")

    if "IF-MEM-002-PROPOSAL" not in interface_ids:
        fail("The proposed membership-removal gap must remain separately identified.")
    if "IF-MEM-002" in interface_ids:
        fail("Membership removal cannot be represented as an approved IF-MEM-002 yet.")

    # Full semantic OpenAPI validation follows duplicate-key and project-specific checks.
    validate_spec(spec)

    print(
        "Identity OpenAPI contract checks passed: "
        f"{len(operation_ids)} unique operations, "
        f"{len(interface_ids)} logical interface identifiers, "
        "requirement annotations, idempotency/CSRF declarations, "
        "and OpenAPI 3.1 validation."
    )
    print("This result validates the contract file only; it does not validate runtime behavior.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
