from __future__ import annotations

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
IDENTITY_PACKAGE = ROOT / "backend" / "modules" / "identity"
FORBIDDEN_RUNTIME_IMPORTS = {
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


class IdentityArchitectureBoundaryTests(unittest.TestCase):
    def test_identity_module_has_no_framework_provider_or_persistence_imports(self) -> None:
        for source in sorted(IDENTITY_PACKAGE.rglob("*.py")):
            tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
            imported: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported.add(node.module.split(".")[0])
            blocked = sorted(imported & FORBIDDEN_RUNTIME_IMPORTS)
            with self.subTest(source=source.relative_to(ROOT)):
                self.assertEqual(blocked, [])

    def test_runtime_identity_package_never_imports_test_support(self) -> None:
        for source in sorted(IDENTITY_PACKAGE.rglob("*.py")):
            tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
            imports_tests = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports_tests.extend(
                        alias.name for alias in node.names
                        if alias.name == "tests" or alias.name.startswith("tests.")
                    )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    if node.module == "tests" or node.module.startswith("tests."):
                        imports_tests.append(node.module)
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
