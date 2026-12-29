"""Direct database tests for the academic semester overlap triggers.

SQLite uses a disposable database upgraded through Alembic. PostgreSQL uses the
explicit disposable CI database after the workflow has applied all migrations.
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError


ROOT = Path(__file__).resolve().parents[1]
POSTGRES_URL = os.getenv("HUDOORAK_TEST_DATABASE_URL")


class SqliteAcademicTermOverlapTriggerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory(prefix="hudoorak-term-overlap-")
        self.database_path = Path(self.temp_dir.name) / "terms.db"
        self.database_url = f"sqlite:///{self.database_path.as_posix()}"
        env = os.environ.copy()
        env["DATABASE_URL"] = self.database_url
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            result.returncode,
            0,
            msg=f"Alembic upgrade failed.\\n{result.stdout}\\n{result.stderr}",
        )

        with sqlite3.connect(self.database_path) as connection:
            self.organization_id = connection.execute(
                "INSERT INTO organizations (name, code) VALUES (?, ?) RETURNING id",
                ("Overlap Trigger Test", f"SQLITE-{uuid4().hex[:12]}"),
            ).fetchone()[0]
            self.year_id = connection.execute(
                """
                INSERT INTO academic_years
                    (organization_id, code, name, starts_on, ends_on, status)
                VALUES (?, ?, ?, ?, ?, ?)
                RETURNING id
                """,
                (
                    self.organization_id, "2026-2027", "2026-2027",
                    "2026-12-27", "2027-08-29", "planned",
                ),
            ).fetchone()[0]
            self.stage_ids = []
            for number in (1, 2):
                stage_id = connection.execute(
                    """
                    INSERT INTO academic_stages
                        (organization_id, code, name, sequence_no, status)
                    VALUES (?, ?, ?, ?, ?)
                    RETURNING id
                    """,
                    (
                        self.organization_id, f"LEVEL-{number}",
                        f"Level {number}", number, "active",
                    ),
                ).fetchone()[0]
                self.stage_ids.append(stage_id)
            connection.commit()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _insert_term(self, connection, code: str, stage_id: int, starts: str, ends: str) -> int:
        return connection.execute(
            """
            INSERT INTO academic_terms
                (organization_id, academic_year_id, academic_stage_id,
                 code, name, starts_on, ends_on, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING id
            """,
            (
                self.organization_id, self.year_id, stage_id,
                code, code, starts, ends, "planned",
            ),
        ).fetchone()[0]

    def test_sqlite_triggers_reject_overlapping_insert_and_update(self) -> None:
        with sqlite3.connect(self.database_path) as connection:
            connection.execute("PRAGMA foreign_keys=ON")
            first_id = self._insert_term(
                connection, "TERM-1", self.stage_ids[0], "2026-12-27", "2027-04-27"
            )
            # Inclusive end date: the following day is a valid next-semester start.
            second_id = self._insert_term(
                connection, "TERM-2", self.stage_ids[0], "2027-04-28", "2027-08-29"
            )
            # The same dates are allowed in another shared stage.
            self._insert_term(
                connection, "OTHER-STAGE", self.stage_ids[1], "2027-01-01", "2027-08-01"
            )
            connection.commit()

            with self.assertRaises(sqlite3.IntegrityError):
                self._insert_term(
                    connection, "OVERLAP-INSERT", self.stage_ids[0],
                    "2027-04-27", "2027-05-10",
                )
            connection.rollback()

            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "UPDATE academic_terms SET starts_on = ? WHERE id = ?",
                    ("2027-04-27", second_id),
                )
            connection.rollback()

            # A no-op update of the same row must not conflict with itself.
            connection.execute(
                "UPDATE academic_terms SET name = ? WHERE id = ?",
                ("Updated semester name", second_id),
            )
            connection.commit()


@unittest.skipUnless(POSTGRES_URL, "requires disposable PostgreSQL test database")
class PostgreSQLAcademicTermOverlapTriggerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine(POSTGRES_URL, pool_pre_ping=True)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()

    def setUp(self) -> None:
        self.suffix = uuid4().hex[:12]
        with self.engine.begin() as connection:
            self.organization_id = connection.execute(
                text(
                    "INSERT INTO organizations (name, code) VALUES (:name, :code) RETURNING id"
                ),
                {"name": "Overlap Trigger Test", "code": f"PG-{self.suffix}"},
            ).scalar_one()
            self.year_id = connection.execute(
                text(
                    """
                    INSERT INTO academic_years
                        (organization_id, code, name, starts_on, ends_on, status)
                    VALUES (:org, :code, :name, DATE '2026-12-27', DATE '2027-08-29', 'planned')
                    RETURNING id
                    """
                ),
                {"org": self.organization_id, "code": self.suffix, "name": self.suffix},
            ).scalar_one()
            self.stage_ids = []
            for number in (1, 2):
                stage_id = connection.execute(
                    text(
                        """
                        INSERT INTO academic_stages
                            (organization_id, code, name, sequence_no, status)
                        VALUES (:org, :code, :name, :number, 'active')
                        RETURNING id
                        """
                    ),
                    {
                        "org": self.organization_id,
                        "code": f"L{number}-{self.suffix}",
                        "name": f"Level {number}",
                        "number": number,
                    },
                ).scalar_one()
                self.stage_ids.append(stage_id)

    def tearDown(self) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                text("DELETE FROM academic_terms WHERE organization_id = :org"),
                {"org": self.organization_id},
            )
            connection.execute(
                text("DELETE FROM academic_years WHERE id = :year"),
                {"year": self.year_id},
            )
            connection.execute(
                text("DELETE FROM academic_stages WHERE organization_id = :org"),
                {"org": self.organization_id},
            )
            connection.execute(
                text("DELETE FROM organizations WHERE id = :org"),
                {"org": self.organization_id},
            )

    def _insert_term(self, code: str, stage_id: int, starts: str, ends: str) -> int:
        with self.engine.begin() as connection:
            return connection.execute(
                text(
                    """
                    INSERT INTO academic_terms
                        (organization_id, academic_year_id, academic_stage_id,
                         code, name, starts_on, ends_on, status)
                    VALUES (:org, :year, :stage, :code, :code,
                            CAST(:starts AS date), CAST(:ends AS date), 'planned')
                    RETURNING id
                    """
                ),
                {
                    "org": self.organization_id,
                    "year": self.year_id,
                    "stage": stage_id,
                    "code": code,
                    "starts": starts,
                    "ends": ends,
                },
            ).scalar_one()

    def test_postgresql_trigger_rejects_overlapping_insert_and_update(self) -> None:
        self._insert_term(
            "TERM-1", self.stage_ids[0], "2026-12-27", "2027-04-27"
        )
        second_id = self._insert_term(
            "TERM-2", self.stage_ids[0], "2027-04-28", "2027-08-29"
        )
        # Same dates in another stage are valid.
        self._insert_term(
            "OTHER-STAGE", self.stage_ids[1], "2027-01-01", "2027-08-01"
        )

        with self.assertRaises(IntegrityError):
            self._insert_term(
                "OVERLAP-INSERT", self.stage_ids[0], "2027-04-27", "2027-05-10"
            )

        with self.assertRaises(IntegrityError):
            with self.engine.begin() as connection:
                connection.execute(
                    text(
                        "UPDATE academic_terms SET starts_on = DATE '2027-04-27' WHERE id = :id"
                    ),
                    {"id": second_id},
                )

        with self.engine.begin() as connection:
            connection.execute(
                text("UPDATE academic_terms SET name = 'Updated semester name' WHERE id = :id"),
                {"id": second_id},
            )


if __name__ == "__main__":
    unittest.main()
