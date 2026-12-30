from __future__ import annotations

import unittest

from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import Base
from backend.models.branch import Branch
from backend.models.employee import Employee
from backend.models.organization import Organization
from backend.models.student import Student
from backend.models.user import User


class IdentityProfileLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")

        @event.listens_for(cls.engine, "connect")
        def enable_foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")

        cls.tables = [
            User.__table__,
            Organization.__table__,
            Branch.__table__,
            Student.__table__,
            Employee.__table__,
        ]
        Base.metadata.create_all(cls.engine, tables=cls.tables)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        self.db = Session(self.engine)
        self.organization = Organization(
            name="Identity Link Test Institution",
            code="IDENTITY-LINK-TEST",
            status="active",
        )
        self.db.add(self.organization)
        self.db.flush()

        self.branch_one = Branch(
            organization_id=self.organization.id,
            name="Branch One",
            code="BR-ONE",
            status="active",
        )
        self.branch_two = Branch(
            organization_id=self.organization.id,
            name="Branch Two",
            code="BR-TWO",
            status="active",
        )
        self.db.add_all([self.branch_one, self.branch_two])
        self.db.flush()

        self.user = User(
            email="identity-link@example.invalid",
            password_hash="test-only-hash",
            is_active=True,
        )
        self.db.add(self.user)
        self.db.flush()

    def tearDown(self):
        self.db.rollback()
        self.db.close()

    def test_user_can_link_to_student_and_employee_profiles(self):
        student = Student(
            organization_id=self.organization.id,
            branch_id=self.branch_one.id,
            student_code="ST-TEST-01",
            full_name="Synthetic Test Student",
            status="active",
            user_id=self.user.id,
        )
        employee_one = Employee(
            organization_id=self.organization.id,
            branch_id=self.branch_one.id,
            employee_code="EMP-TEST-01",
            full_name="Synthetic Test Employee",
            status="active",
            user_id=self.user.id,
        )
        employee_two = Employee(
            organization_id=self.organization.id,
            branch_id=self.branch_two.id,
            employee_code="EMP-TEST-02",
            full_name="Synthetic Test Employee",
            status="active",
            user_id=self.user.id,
        )
        self.db.add_all([student, employee_one, employee_two])
        self.db.flush()

        self.assertEqual(student.user.id, self.user.id)
        self.assertEqual(employee_one.user.id, self.user.id)
        self.assertEqual(
            {profile.id for profile in self.user.student_profiles},
            {student.id},
        )
        self.assertEqual(
            {profile.id for profile in self.user.employee_profiles},
            {employee_one.id, employee_two.id},
        )

    def test_student_account_link_is_unique_per_organization(self):
        self.db.add(Student(
            organization_id=self.organization.id,
            branch_id=self.branch_one.id,
            student_code="ST-TEST-02",
            full_name="Synthetic Test Student One",
            user_id=self.user.id,
        ))
        self.db.flush()

        self.db.add(Student(
            organization_id=self.organization.id,
            branch_id=self.branch_two.id,
            student_code="ST-TEST-03",
            full_name="Synthetic Test Student Two",
            user_id=self.user.id,
        ))
        with self.assertRaises(IntegrityError):
            self.db.flush()

    def test_employee_account_link_is_unique_per_branch(self):
        self.db.add(Employee(
            organization_id=self.organization.id,
            branch_id=self.branch_one.id,
            employee_code="EMP-TEST-03",
            full_name="Synthetic Test Employee One",
            user_id=self.user.id,
        ))
        self.db.flush()

        self.db.add(Employee(
            organization_id=self.organization.id,
            branch_id=self.branch_one.id,
            employee_code="EMP-TEST-04",
            full_name="Synthetic Test Employee Two",
            user_id=self.user.id,
        ))
        with self.assertRaises(IntegrityError):
            self.db.flush()

    def test_existing_profiles_can_remain_unlinked(self):
        student = Student(
            organization_id=self.organization.id,
            branch_id=self.branch_one.id,
            student_code="ST-LEGACY",
            full_name="Unlinked Existing Profile",
        )
        employee = Employee(
            organization_id=self.organization.id,
            branch_id=self.branch_one.id,
            employee_code="EMP-LEGACY",
            full_name="Unlinked Existing Employee",
        )
        self.db.add_all([student, employee])
        self.db.flush()

        self.assertIsNone(student.user_id)
        self.assertIsNone(employee.user_id)

    def test_profile_cannot_reference_a_missing_user(self):
        student = Student(
            organization_id=self.organization.id,
            branch_id=self.branch_one.id,
            student_code="ST-INVALID-USER",
            full_name="Invalid User Reference",
            user_id=999999,
        )
        self.db.add(student)
        with self.assertRaises(IntegrityError):
            self.db.flush()


if __name__ == "__main__":
    unittest.main(verbosity=2)
