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
STAGE_REVISION = "20261229_academic_stages"
CURRENT_REVISION = "20261231_course_enrollment_freeze"
COURSE_FREEZE_REVISION = "20261231_course_enrollment_freeze"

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

    def test_shared_stage_migration_refuses_duplicate_level_sequences_without_schema_changes(self):
        project_root = Path(__file__).resolve().parents[1]

        with tempfile.TemporaryDirectory(
            prefix="hudoorak-duplicate-academic-levels-"
        ) as tmp:
            database_path = Path(tmp) / "duplicate-levels.db"
            env = os.environ.copy()
            env["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"
            self._run_alembic(project_root, env, PREVIOUS_REVISION)

            with closing(sqlite3.connect(database_path)) as connection:
                organization_id = connection.execute(
                    "INSERT INTO organizations (name, code) VALUES (?, ?)",
                    ("Duplicate Level Test Institution", "DUP-LEVEL-TEST"),
                ).lastrowid
                faculty_id = connection.execute(
                    "INSERT INTO faculties (organization_id, code, name) VALUES (?, ?, ?)",
                    (organization_id, "TECH", "Technology Faculty"),
                ).lastrowid
                department_id = connection.execute(
                    "INSERT INTO departments (organization_id, faculty_id, code, name) VALUES (?, ?, ?, ?)",
                    (organization_id, faculty_id, "IT", "Information Technology"),
                ).lastrowid
                specialization_id = connection.execute(
                    "INSERT INTO specializations (organization_id, department_id, code, name) VALUES (?, ?, ?, ?)",
                    (organization_id, department_id, "IT", "Information Technology"),
                ).lastrowid
                connection.executemany(
                    """
                    INSERT INTO study_levels
                        (organization_id, specialization_id, code, name, sequence_no)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    [
                        (organization_id, specialization_id, "L1-A", "Level One A", 1),
                        (organization_id, specialization_id, "L1-B", "Level One B", 1),
                    ],
                )
                connection.commit()

            result = subprocess.run(
                [sys.executable, "-m", "alembic", "upgrade", "head"],
                cwd=project_root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(
                "duplicate study-level sequence numbers",
                result.stdout + result.stderr,
            )

            # Preflight occurs before creating any new table or advancing the
            # revision marker, so the original SQLite schema remains intact.
            with closing(sqlite3.connect(database_path)) as connection:
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                self.assertNotIn("academic_stages", tables)
                self.assertNotIn("study_level_stages", tables)
                version = connection.execute(
                    "SELECT version_num FROM alembic_version"
                ).fetchone()[0]
                self.assertIn(
                    version,
                    {PREVIOUS_REVISION, "20261224_hud04_permissions"},
                )

    def test_academic_term_stage_migration_refuses_unmapped_existing_terms(self):
        project_root = Path(__file__).resolve().parents[1]

        with tempfile.TemporaryDirectory(prefix="hudoorak-existing-academic-terms-") as tmp:
            database_path = Path(tmp) / "existing-terms.db"
            env = os.environ.copy()
            env["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"
            self._run_alembic(project_root, env, STAGE_REVISION)

            with closing(sqlite3.connect(database_path)) as connection:
                organization_id = connection.execute(
                    "INSERT INTO organizations (name, code) VALUES (?, ?)",
                    ("Existing Terms Institution", "EXISTING-TERMS"),
                ).lastrowid
                academic_year_id = connection.execute(
                    """
                    INSERT INTO academic_years
                        (organization_id, code, name, starts_on, ends_on, status)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (organization_id, "2026-2027", "2026-2027", "2026-12-27", "2027-08-29", "planned"),
                ).lastrowid
                connection.execute(
                    """
                    INSERT INTO academic_stages
                        (organization_id, code, name, sequence_no, status)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (organization_id, "LEVEL-1", "المستوى الأول", 1, "active"),
                )
                connection.execute(
                    """
                    INSERT INTO academic_terms
                        (organization_id, academic_year_id, code, name, starts_on, ends_on, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        organization_id, academic_year_id, "TERM-1",
                        "الفصل الأول", "2026-12-27", "2027-04-30", "planned",
                    ),
                )
                connection.commit()

            with self.assertRaises(AssertionError) as raised:
                self._run_alembic(project_root, env, CURRENT_REVISION)
            self.assertIn("Cannot assign existing academic_terms", str(raised.exception))

            with closing(sqlite3.connect(database_path)) as connection:
                columns = {
                    row[1] for row in connection.execute("PRAGMA table_info('academic_terms')")
                }
                self.assertNotIn("academic_stage_id", columns)
                version = connection.execute(
                    "SELECT version_num FROM alembic_version"
                ).fetchone()[0]
                self.assertEqual(version, STAGE_REVISION)


    def test_course_enrollment_freeze_migration_updates_sqlite_status_check(self):
        project_root = Path(__file__).resolve().parents[1]

        with tempfile.TemporaryDirectory(prefix="hudoorak-course-enrollment-freeze-") as tmp:
            database_path = Path(tmp) / "course-freeze.db"
            env = os.environ.copy()
            env["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"

            self._run_alembic(project_root, env, COURSE_FREEZE_REVISION)

            with closing(sqlite3.connect(database_path)) as connection:
                create_sql = connection.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name='student_course_enrollments'"
                ).fetchone()[0]
                self.assertIn("'frozen'", create_sql)
                version = connection.execute(
                    "SELECT version_num FROM alembic_version"
                ).fetchone()[0]
                self.assertEqual(version, COURSE_FREEZE_REVISION)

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

                # Seed pre-existing specialization levels: the new migration
                # must preserve these rows and map equal sequence numbers to
                # one shared institution-wide stage.
                faculty_id = connection.execute(
                    "INSERT INTO faculties (organization_id, code, name) VALUES (?, ?, ?)",
                    (organization_id, "TECH", "Technology Faculty"),
                ).lastrowid
                for code, name in (("IT", "Information Technology"), ("IS", "Information Systems"), ("ECOM", "E-Commerce")):
                    department_id = connection.execute(
                        "INSERT INTO departments (organization_id, faculty_id, code, name) VALUES (?, ?, ?, ?)",
                        (organization_id, faculty_id, f"D-{code}", f"Department {name}"),
                    ).lastrowid
                    specialization_id = connection.execute(
                        "INSERT INTO specializations (organization_id, department_id, code, name) VALUES (?, ?, ?, ?)",
                        (organization_id, department_id, code, name),
                    ).lastrowid
                    connection.execute(
                        "INSERT INTO study_levels (organization_id, specialization_id, code, name, sequence_no) VALUES (?, ?, ?, ?, ?)",
                        (organization_id, specialization_id, "L1", "Level One", 1),
                    )
                    if code == "IT":
                        connection.execute(
                            "INSERT INTO study_levels (organization_id, specialization_id, code, name, sequence_no) VALUES (?, ?, ?, ?, ?)",
                            (organization_id, specialization_id, "L2", "Level Two", 2),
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
                    "academic_stages",
                    "study_level_stages",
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

                stage_rows = connection.execute(
                    "SELECT id, sequence_no FROM academic_stages WHERE organization_id = ? ORDER BY sequence_no",
                    (organization_id,),
                ).fetchall()
                self.assertEqual([row[1] for row in stage_rows], [1, 2])
                stage_one_id = stage_rows[0][0]
                sequence_one_assignments = connection.execute(
                    "SELECT academic_stage_id FROM study_level_stages WHERE organization_id = ? AND sequence_no = 1",
                    (organization_id,),
                ).fetchall()
                self.assertEqual(len(sequence_one_assignments), 3)
                self.assertEqual({row[0] for row in sequence_one_assignments}, {stage_one_id})
                self.assertEqual(
                    connection.execute(
                        "SELECT COUNT(*) FROM study_level_stages WHERE organization_id = ?",
                        (organization_id,),
                    ).fetchone()[0],
                    4,
                )
                unique_indexes = {
                    row[1]
                    for row in connection.execute("PRAGMA index_list('study_levels')")
                    if row[2]
                }
                self.assertTrue(
                    {
                        "uq_study_levels_org_spec_sequence",
                        "uq_study_levels_org_spec_id_sequence",
                    }.issubset(unique_indexes),
                    {"uq_study_levels_org_spec_sequence", "uq_study_levels_org_spec_id_sequence"} - unique_indexes,
                )

                actual_permissions = {
                    row[0]
                    for row in connection.execute("SELECT code FROM permissions")
                }
                self.assertTrue(
                    NEW_ADMIN_PERMISSIONS.issubset(actual_permissions),
                    NEW_ADMIN_PERMISSIONS - actual_permissions,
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

                # The existing bootstrap administrator retains all six original
                # grants and receives exactly the eight new administrative grants.
                self.assertTrue(
                    LEGACY_PERMISSIONS.union(NEW_ADMIN_PERMISSIONS).issubset(
                        role_permissions(admin_role_id)
                    )
                )

                # The migration must not widen unrelated custom or global roles.
                self.assertTrue(
                    NEW_ADMIN_PERMISSIONS.isdisjoint(role_permissions(unrelated_role_id))
                )
                self.assertTrue(
                    NEW_ADMIN_PERMISSIONS.isdisjoint(role_permissions(system_role_id))
                )

                self.assertEqual(
                    connection.execute("PRAGMA foreign_key_check").fetchall(),
                    [],
                )


if __name__ == "__main__":
    unittest.main()
