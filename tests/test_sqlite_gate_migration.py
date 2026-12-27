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
CURRENT_REVISION = "20261227_hud05c_historical_mapping"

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

    def test_academic_stage_migration_preserves_legacy_rows_unmapped(self):
        project_root = Path(__file__).resolve().parents[1]

        with tempfile.TemporaryDirectory(prefix="hudoorak-academic-stage-legacy-") as tmp:
            database_path = Path(tmp) / "legacy-academic.db"
            env = os.environ.copy()
            env["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"
            self._run_alembic(project_root, env, "20261224_hud04_permissions")

            with closing(sqlite3.connect(database_path)) as connection:
                organization_id = connection.execute(
                    "INSERT INTO organizations (name, code) VALUES (?, ?)",
                    ("Legacy Academic Institution", "LEGACY-ACADEMIC"),
                ).lastrowid
                branch_id = connection.execute(
                    "INSERT INTO branches (organization_id, name, code) VALUES (?, ?, ?)",
                    (organization_id, "Legacy Branch", "LEGACY-BRANCH"),
                ).lastrowid
                faculty_id = connection.execute(
                    "INSERT INTO faculties (organization_id, code, name) VALUES (?, ?, ?)",
                    (organization_id, "FAC", "Faculty"),
                ).lastrowid
                department_id = connection.execute(
                    "INSERT INTO departments (organization_id, faculty_id, code, name) VALUES (?, ?, ?, ?)",
                    (organization_id, faculty_id, "DEP", "Department"),
                ).lastrowid
                specialization_id = connection.execute(
                    "INSERT INTO specializations (organization_id, department_id, code, name) VALUES (?, ?, ?, ?)",
                    (organization_id, department_id, "SPEC", "Specialization"),
                ).lastrowid
                year_id = connection.execute(
                    "INSERT INTO academic_years (organization_id, code, name, starts_on, ends_on) VALUES (?, ?, ?, ?, ?)",
                    (organization_id, "AY-LEGACY", "Legacy Year", "2026-09-01", "2027-06-30"),
                ).lastrowid
                term_id = connection.execute(
                    "INSERT INTO academic_terms (organization_id, academic_year_id, code, name, starts_on, ends_on) VALUES (?, ?, ?, ?, ?, ?)",
                    (organization_id, year_id, "S1", "Semester One", "2026-09-01", "2027-01-15"),
                ).lastrowid
                level_id = connection.execute(
                    "INSERT INTO study_levels (organization_id, specialization_id, code, name, sequence_no) VALUES (?, ?, ?, ?, ?)",
                    (organization_id, specialization_id, "L1", "Level One", 1),
                ).lastrowid
                group_id = connection.execute(
                    "INSERT INTO academic_groups (organization_id, branch_id, academic_year_id, specialization_id, study_level_id, code, name) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (organization_id, branch_id, year_id, specialization_id, level_id, "G1", "Group One"),
                ).lastrowid
                student_id = connection.execute(
                    "INSERT INTO students (organization_id, branch_id, student_code, full_name) VALUES (?, ?, ?, ?)",
                    (organization_id, branch_id, "ST-LEGACY", "Legacy Student"),
                ).lastrowid
                enrollment_id = connection.execute(
                    "INSERT INTO student_term_enrollments (organization_id, branch_id, student_id, academic_term_id, academic_group_id) VALUES (?, ?, ?, ?, ?)",
                    (organization_id, branch_id, student_id, term_id, group_id),
                ).lastrowid
                course_id = connection.execute(
                    "INSERT INTO courses (organization_id, department_id, code, name) VALUES (?, ?, ?, ?)",
                    (organization_id, department_id, "COURSE-LEGACY", "Legacy Course"),
                ).lastrowid
                offering_id = connection.execute(
                    "INSERT INTO course_offerings (organization_id, branch_id, academic_term_id, course_id, specialization_id, study_level_id) VALUES (?, ?, ?, ?, ?, ?)",
                    (organization_id, branch_id, term_id, course_id, specialization_id, level_id),
                ).lastrowid
                course_group_link_id = connection.execute(
                    "INSERT INTO course_offering_groups (organization_id, branch_id, academic_term_id, course_offering_id, academic_group_id) VALUES (?, ?, ?, ?, ?)",
                    (organization_id, branch_id, term_id, offering_id, group_id),
                ).lastrowid
                student_course_enrollment_id = connection.execute(
                    "INSERT INTO student_course_enrollments (organization_id, branch_id, academic_term_id, student_term_enrollment_id, course_offering_id, academic_group_id) VALUES (?, ?, ?, ?, ?, ?)",
                    (organization_id, branch_id, term_id, enrollment_id, offering_id, group_id),
                ).lastrowid
                connection.commit()

            self._run_alembic(project_root, env, "head")

            with closing(sqlite3.connect(database_path)) as connection:
                self.assertEqual(
                    connection.execute("SELECT id, academic_stage_id FROM academic_terms").fetchone(),
                    (term_id, None),
                )
                self.assertEqual(
                    connection.execute("SELECT id, academic_stage_id FROM study_levels").fetchone(),
                    (level_id, None),
                )
                self.assertEqual(
                    connection.execute("SELECT id, academic_stage_id FROM academic_groups").fetchone(),
                    (group_id, None),
                )
                self.assertEqual(
                    connection.execute("SELECT id, academic_year_id, academic_stage_id FROM student_term_enrollments").fetchone(),
                    (enrollment_id, None, None),
                )
                self.assertEqual(
                    connection.execute("SELECT id, academic_year_id, academic_stage_id FROM course_offerings").fetchone(),
                    (offering_id, None, None),
                )
                self.assertEqual(
                    connection.execute("SELECT id, academic_year_id, academic_stage_id FROM course_offering_groups").fetchone(),
                    (course_group_link_id, None, None),
                )
                self.assertEqual(
                    connection.execute("SELECT id, academic_year_id, academic_stage_id FROM student_course_enrollments").fetchone(),
                    (student_course_enrollment_id, None, None),
                )
                self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])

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
                    "academic_stages",
                    "academic_calendar_locks",
                    "student_course_enrollment_events",
                    "academic_historical_mapping_batches",
                    "academic_historical_mapping_events",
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

                expected_stage_columns = {
                    "academic_terms": {"academic_stage_id"},
                    "study_levels": {"department_id", "academic_stage_id"},
                    "academic_groups": {"academic_stage_id"},
                    "student_term_enrollments": {"academic_year_id", "academic_stage_id"},
                    "course_offerings": {"academic_year_id", "academic_stage_id"},
                    "course_offering_groups": {"academic_year_id", "academic_stage_id"},
                    "student_course_enrollments": {"academic_year_id", "academic_stage_id", "withdrawal_reason"},
                }
                for table_name, expected_columns in expected_stage_columns.items():
                    actual_columns = {
                        row[1] for row in connection.execute(f"PRAGMA table_info({table_name})")
                    }
                    self.assertTrue(
                        expected_columns.issubset(actual_columns),
                        f"{table_name} missing stage-scope columns: {expected_columns - actual_columns}",
                    )

                check_sql = {
                    table: connection.execute(
                        "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
                        (table,),
                    ).fetchone()[0]
                    for table in (
                        "study_levels", "student_term_enrollments", "course_offerings",
                        "course_offering_groups", "student_course_enrollments",
                    )
                }
                for table, constraint in {
                    "study_levels": "ck_study_levels_stage_scope_pair",
                    "student_term_enrollments": "ck_student_term_enrollments_year_stage_pair",
                    "course_offerings": "ck_course_offerings_year_stage_pair",
                    "course_offering_groups": "ck_course_offering_groups_year_stage_pair",
                    "student_course_enrollments": "ck_student_course_enrollments_year_stage_pair",
                }.items():
                    self.assertIn(constraint, check_sql[table])

                batch_columns = {
                    row[1] for row in connection.execute(
                        "PRAGMA table_info(academic_historical_mapping_batches)"
                    )
                }
                self.assertTrue(
                    {"created_by", "reviewed_by", "status", "mapping_payload", "preview_payload", "fingerprint"}.issubset(batch_columns)
                )
                event_columns = {
                    row[1] for row in connection.execute(
                        "PRAGMA table_info(academic_historical_mapping_events)"
                    )
                }
                self.assertTrue(
                    {"batch_id", "source_table", "source_id", "before_values", "after_values", "created_by"}.issubset(event_columns)
                )
                self.assertEqual(
                    connection.execute("PRAGMA foreign_key_check").fetchall(),
                    [],
                )


if __name__ == "__main__":
    unittest.main()
