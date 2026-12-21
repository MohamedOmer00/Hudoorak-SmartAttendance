from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


class SqliteGateMigrationTests(unittest.TestCase):
    def test_alembic_upgrade_head_creates_local_gate_schema(self):
        project_root = Path(__file__).resolve().parents[1]

        with tempfile.TemporaryDirectory(
            prefix="hudoorak-sqlite-migration-"
        ) as tmp:
            database_path = Path(tmp) / "gate-test.db"

            env = os.environ.copy()
            env["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"

            result = subprocess.run(
                [sys.executable, "-m", "alembic", "upgrade", "head"],
                cwd=project_root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(
                result.returncode,
                0,
                msg=(
                    f"Alembic upgrade failed.\n"
                    f"STDOUT:\n{result.stdout}\n"
                    f"STDERR:\n{result.stderr}"
                ),
            )

            with closing(sqlite3.connect(database_path)) as connection:
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }

                expected = {
                    "organizations",
                    "branches",
                    "students",
                    "biometric_consents",
                    "face_embeddings",
                    "gate_attendance_events",
                    "gate_attendance_states",
                    "attendance_points",
                    "attendance_devices",
                    "biometric_capture_devices",
                    "local_gate_audit_events",
                    "alembic_version",
                }

                self.assertTrue(
                    expected.issubset(tables),
                    expected - tables,
                )

                version = connection.execute(
                    "SELECT version_num FROM alembic_version"
                ).fetchone()[0]

                self.assertEqual(version, "20261221_hud03f_camera_capture_devices")

                self.assertEqual(
                    connection.execute(
                        "PRAGMA foreign_key_check"
                    ).fetchall(),
                    [],
                )


if __name__ == "__main__":
    unittest.main()