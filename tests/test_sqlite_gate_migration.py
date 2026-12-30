from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


PREVIOUS_REVISION = "20261221_hud03f_camera_capture_devices"
CURRENT_REVISION = "20261230_attendance_correction_workflow"

LEGACY_PERMISSIONS = {
    "attendance.points.manage",
    "attendance.devices.manage",
    "retention.holds.manage",
    "attendance.gate.correct",
    "attendance.gate.manual",
    "roles.assign",
}
NEW_ADMIN_PERMISSIONS = {
    "identity.users.manage",
    "identity.memberships.manage",
    "academic.structure.manage",
    "academic.students.manage",
    "academic.enrollments.manage",
    "academic.courses.manage",
    "academic.schedule.manage",
    "academic.lecture_attendance.manual",
    "academic.attendance.corrections.review",
}
NEW_IDENTITY_PERMISSIONS = {
    "student.profile.read",
    "student.attendance.read",
    "faculty.lectures.read",
    "faculty.lecture_sessions.open",
    "faculty.lecture_sessions.close",
    "faculty.attendance.read",
    "faculty.attendance.manual",
    "student.attendance.corrections.request",
}
STUDENT_ROLE_PERMISSIONS = {
    "student.profile.read",
    "student.attendance.read",
    "student.attendance.corrections.request",
}
FACULTY_ROLE_PERMISSIONS = {
    "faculty.lectures.read",
    "faculty.lecture_sessions.open",
    "faculty.lecture_sessions.close",
    "faculty.attendance.read",
    "faculty.attendance.manual",
}


class SqliteGateMigrationTests(unittest.TestCase):
    def _run_alembic(self, project_root: Path, env: dict[str, str], revision: str) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", revision],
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
                f"Alembic upgrade to {revision} failed.\n"
                f"STDOUT:\n{result.stdout}\n"
                f"STDERR:\n{result.stderr}"
            ),
        )

    def test_upgrade_creates_local_schema_and_upgrades_existing_bootstrap_admin(self):
        project_root = Path(__file__).resolve().parents[1]

        with tempfile.TemporaryDirectory(
            prefix="hudoorak-sqlite-migration-"
        ) as tmp:
            database_path = Path(tmp) / "gate-test.db"
            env = os.environ.copy()
            env["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"

            # Stop immediately before the new permission migration and seed
            # representative data from a previously bootstrapped installation.
            self._run_alembic(project_root, env, PREVIOUS_REVISION)

            with closing(sqlite3.connect(database_path)) as connection:
                organization_id = connection.execute(
                    "INSERT INTO organizations (name, code) VALUES (?, ?)",
                    ("Existing Hudoorak Institution", "EXISTING-ADMIN-TEST"),
                ).lastrowid

                admin_role_id = connection.execute(
                    """
                    INSERT INTO roles (organization_id, code, name, is_system, is_active)
                    VALUES (?, ?, ?, 0, 1)
                    """,
                    (organization_id, "bootstrap_branch_admin", "Existing Branch Administrator"),
                ).lastrowid

                unrelated_role_id = connection.execute(
                    """
                    INSERT INTO roles (organization_id, code, name, is_system, is_active)
                    VALUES (?, ?, ?, 0, 1)
                    """,
                    (organization_id, "academic_employee", "Academic Employee"),
                ).lastrowid

                system_role_id = connection.execute(
                    """
                    INSERT INTO roles (organization_id, code, name, is_system, is_active)
                    VALUES (NULL, ?, ?, 1, 1)
                    """,
                    ("global_system_operator", "Global System Operator"),
                ).lastrowid

                legacy_permission_rows = connection.execute(
                    "SELECT id, code FROM permissions WHERE code IN ({})".format(
                        ",".join("?" for _ in LEGACY_PERMISSIONS)
                    ),
                    tuple(sorted(LEGACY_PERMISSIONS)),
                ).fetchall()
                legacy_permission_ids = {code: permission_id for permission_id, code in legacy_permission_rows}
                self.assertEqual(set(legacy_permission_ids), LEGACY_PERMISSIONS)

                connection.executemany(
                    "INSERT INTO role_permissions (role_id, permission_id) VALUES (?, ?)",
                    [
                        (admin_role_id, permission_id)
                        for permission_id in legacy_permission_ids.values()
                    ],
                )
                connection.commit()

            # Upgrade an existing database that already contains the manager.
            self._run_alembic(project_root, env, "head")

            with closing(sqlite3.connect(database_path)) as connection:
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                expected_tables = {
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
                    "users",
                    "memberships",
                    "roles",
                    "permissions",
                    "role_permissions",
                    "alembic_version",
                }
                self.assertTrue(
                    expected_tables.issubset(tables),
                    expected_tables - tables,
                )

                version = connection.execute(
                    "SELECT version_num FROM alembic_version"
                ).fetchone()[0]
                self.assertEqual(version, CURRENT_REVISION)

                actual_permissions = {
                    row[0]
                    for row in connection.execute("SELECT code FROM permissions")
                }
                self.assertTrue(
                    NEW_ADMIN_PERMISSIONS.issubset(actual_permissions),
                    NEW_ADMIN_PERMISSIONS - actual_permissions,
                )
                self.assertTrue(
                    NEW_IDENTITY_PERMISSIONS.issubset(actual_permissions),
                    NEW_IDENTITY_PERMISSIONS - actual_permissions,
                )

                def role_permissions(role_id: int) -> set[str]:
                    return {
                        row[0]
                        for row in connection.execute(
                            """
                            SELECT permissions.code
                            FROM role_permissions
                            JOIN permissions
                              ON permissions.id = role_permissions.permission_id
                            WHERE role_permissions.role_id = ?
                            """,
                            (role_id,),
                        )
                    }

                def global_role_id(code: str) -> int:
                    result = connection.execute(
                        "SELECT id FROM roles WHERE organization_id IS NULL AND code = ? AND is_system = 1 AND is_active = 1",
                        (code,),
                    ).fetchone()
                    self.assertIsNotNone(result, f"Missing global system role: {code}")
                    return int(result[0])

                # The existing bootstrap administrator retains its original
                # grants and receives the eight existing admin permissions.
                self.assertTrue(
                    LEGACY_PERMISSIONS.union(NEW_ADMIN_PERMISSIONS).issubset(
                        role_permissions(admin_role_id)
                    )
                )

                # Student and faculty receive only their own narrow portal grants.
                student_role_id = global_role_id("student")
                faculty_role_id = global_role_id("faculty")
                self.assertEqual(role_permissions(student_role_id), STUDENT_ROLE_PERMISSIONS)
                self.assertEqual(role_permissions(faculty_role_id), FACULTY_ROLE_PERMISSIONS)

                # Neither unrelated custom roles nor existing global roles are widened.
                self.assertTrue(
                    NEW_ADMIN_PERMISSIONS.union(NEW_IDENTITY_PERMISSIONS).isdisjoint(
                        role_permissions(unrelated_role_id)
                    )
                )
                self.assertTrue(
                    NEW_ADMIN_PERMISSIONS.union(NEW_IDENTITY_PERMISSIONS).isdisjoint(
                        role_permissions(system_role_id)
                    )
                )

                self.assertEqual(
                    connection.execute("PRAGMA foreign_key_check").fetchall(),
                    [],
                )


if __name__ == "__main__":
    unittest.main()
