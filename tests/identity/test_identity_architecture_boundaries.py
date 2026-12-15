from __future__ import annotations

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
IDENTITY_PACKAGE = ROOT / "backend" / "modules" / "identity"
DOMAIN_AND_PORTS = (
    IDENTITY_PACKAGE / "domain",
    IDENTITY_PACKAGE / "ports",
)
FORBIDDEN_DOMAIN_IMPORTS = {
    "fastapi",
    "sqlalchemy",
    "alembic",
    "argon2",
    "passlib",
    "redis",
    "twilio",
    "sendgrid",
    "boto3",
}


def _imports(source: Path) -> tuple[set[str], set[str]]:
    tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    modules: set[str] = set()
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name)
                roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
            roots.add(node.module.split(".")[0])
    return modules, roots


class IdentityArchitectureBoundaryTests(unittest.TestCase):
    def test_identity_domain_and_ports_have_no_framework_or_persistence_imports(self) -> None:
        for package in DOMAIN_AND_PORTS:
            for source in sorted(package.rglob("*.py")):
                _, roots = _imports(source)
                blocked = sorted(roots & FORBIDDEN_DOMAIN_IMPORTS)
                with self.subTest(source=source.relative_to(ROOT)):
                    self.assertEqual(blocked, [])

    def test_identity_domain_and_ports_never_depend_on_infrastructure(self) -> None:
        for package in DOMAIN_AND_PORTS:
            for source in sorted(package.rglob("*.py")):
                modules, _ = _imports(source)
                forbidden = sorted(
                    module for module in modules
                    if module.startswith("backend.modules.identity.infrastructure")
                )
                with self.subTest(source=source.relative_to(ROOT)):
                    self.assertEqual(forbidden, [])

    def test_runtime_identity_package_never_imports_test_support(self) -> None:
        for source in sorted(IDENTITY_PACKAGE.rglob("*.py")):
            modules, _ = _imports(source)
            imports_tests = sorted(
                module for module in modules
                if module == "tests" or module.startswith("tests.")
            )
            with self.subTest(source=source.relative_to(ROOT)):
                self.assertEqual(imports_tests, [])

    def test_no_fake_adapter_module_is_inside_the_runtime_identity_package(self) -> None:
        fake_modules = [
            str(path.relative_to(ROOT))
            for path in IDENTITY_PACKAGE.rglob("*")
            if path.is_file() and (
                path.name == "fakes.py" or path.name.startswith("fake_")
            )
        ]
        self.assertEqual(fake_modules, [])


if __name__ == "__main__":
    unittest.main()
