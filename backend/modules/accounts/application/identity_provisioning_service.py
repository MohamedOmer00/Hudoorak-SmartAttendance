from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.branch import Branch
from backend.models.employee import Employee
from backend.models.membership import Membership
from backend.models.membership_role import MembershipRole
from backend.models.organization import Organization
from backend.models.role import Role
from backend.models.role_permission import RolePermission
from backend.models.permission import Permission
from backend.models.student import Student
from backend.models.user import User
from backend.modules.accounts.application.account_service import create_account
from backend.modules.authorization.application.authorization_service import (
    PermissionDeniedError,
    require_permission,
)
from backend.modules.memberships.application.membership_service import (
    create_membership,
)


class IdentityProvisioningError(Exception):
    """Base error for atomic student/faculty provisioning."""


class ProvisioningValidationError(IdentityProvisioningError):
    """The requested account/profile state is not eligible for provisioning."""


class ProvisioningNotFoundError(IdentityProvisioningError):
    """The requested profile, user, or institutional context was not found."""


class ProvisioningConflictError(IdentityProvisioningError):
    """The requested identity/profile link or role already exists."""


class ProvisioningConfigurationError(IdentityProvisioningError):
    """The fixed system role seed is missing or has drifted from its contract."""


ROLE_PERMISSION_CODES: dict[str, frozenset[str]] = {
    "student": frozenset({
        "student.profile.read",
        "student.attendance.read",
        "student.attendance.corrections.request",
    }),
    "faculty": frozenset({
        "faculty.lectures.read",
        "faculty.lecture_sessions.open",
        "faculty.lecture_sessions.close",
        "faculty.attendance.read",
        "faculty.attendance.manual",
    }),
}


def _ensure_sqlite_outer_transaction(db: Session) -> None:
    """
    Ensure SQLite has a physical outer transaction before account_service
    creates a SAVEPOINT. With sqlite3 legacy transaction control, a SAVEPOINT
    issued before the first DML can become the outermost transaction; releasing
    it would commit identity rows before the caller's transaction can roll back.
    """
    connection = db.connection()
    if connection.dialect.name != "sqlite":
        return

    raw_connection = connection.connection.driver_connection
    if not raw_connection.in_transaction:
        connection.exec_driver_sql("BEGIN")


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _authorize_provisioning(
    db: Session,
    *,
    actor_user_id: int,
    organization_id: int,
    branch_id: int,
    profile_permission: str,
) -> None:
    if min(actor_user_id, organization_id, branch_id) < 1:
        raise PermissionDeniedError("A valid authenticated administrative context is required.")

    organization = db.scalar(
        select(Organization).where(
            Organization.id == organization_id,
            Organization.status == "active",
        )
    )
    branch = db.scalar(
        select(Branch).where(
            Branch.id == branch_id,
            Branch.organization_id == organization_id,
            Branch.status == "active",
        )
    )
    if organization is None or branch is None:
        raise PermissionDeniedError("The authenticated organization or branch is unavailable.")

    # These are deliberately separate from roles.assign. Provisioning may
    # attach only one fixed, migration-seeded role and cannot accept arbitrary
    # role IDs or permissions from the caller.
    for permission_code in (
        "identity.users.manage",
        "identity.memberships.manage",
        profile_permission,
    ):
        require_permission(
            db,
            actor_user_id,
            organization_id,
            branch_id,
            permission_code,
        )


def _get_or_create_user(
    db: Session,
    *,
    user_id: int | None,
    email: str | None,
    phone: str | None,
    password: str | None,
) -> tuple[User, bool]:
    if user_id is not None:
        user = db.scalar(
            select(User).where(User.id == user_id).with_for_update()
        )
        if user is None:
            raise ProvisioningNotFoundError("The requested login account was not found.")
        if not user.is_active:
            raise ProvisioningValidationError("An inactive login account cannot be provisioned.")
        if email is not None or phone is not None or password is not None:
            raise ProvisioningValidationError(
                "Existing-account provisioning cannot also change login credentials."
            )
        return user, False

    if not isinstance(password, str) or len(password) < 12:
        raise ProvisioningValidationError("A password of at least 12 characters is required.")
    if not email and not phone:
        raise ProvisioningValidationError("At least one email address or phone number is required.")

    user = create_account(
        db,
        email=email,
        phone=phone,
        password=password,
    )
    return user, True


def _get_or_create_membership(
    db: Session,
    *,
    user: User,
    organization_id: int,
) -> tuple[Membership, bool]:
    membership = db.scalar(
        select(Membership)
        .where(
            Membership.user_id == user.id,
            Membership.organization_id == organization_id,
        )
        .with_for_update()
    )
    if membership is None:
        return create_membership(
            db,
            user_id=user.id,
            organization_id=organization_id,
            status="active",
        ), True

    if membership.status != "active":
        raise ProvisioningValidationError(
            "The existing organization membership is not active; resolve its status first."
        )
    if membership.expires_at is not None and _as_utc(membership.expires_at) <= datetime.now(timezone.utc):
        raise ProvisioningValidationError(
            "The existing organization membership has expired."
        )
    return membership, False


def _fixed_system_role(
    db: Session,
    *,
    role_code: str,
) -> Role:
    expected_permissions = ROLE_PERMISSION_CODES[role_code]
    role = db.scalar(
        select(Role).where(
            Role.code == role_code,
            Role.organization_id.is_(None),
            Role.is_system.is_(True),
            Role.is_active.is_(True),
        )
    )
    if role is None:
        raise ProvisioningConfigurationError(
            f"The required system role '{role_code}' is not installed."
        )

    actual_permissions = frozenset(
        db.scalars(
            select(Permission.code)
            .select_from(RolePermission)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(RolePermission.role_id == role.id)
        ).all()
    )
    if actual_permissions != expected_permissions:
        raise ProvisioningConfigurationError(
            f"The system role '{role_code}' permissions do not match the fixed provisioning contract."
        )
    return role


def _assign_fixed_role(
    db: Session,
    *,
    membership: Membership,
    role: Role,
    actor_user_id: int,
    organization_id: int,
    branch_id: int,
) -> MembershipRole:
    existing = db.scalar(
        select(MembershipRole).where(
            MembershipRole.membership_id == membership.id,
            MembershipRole.organization_id == organization_id,
            MembershipRole.role_id == role.id,
            MembershipRole.branch_id == branch_id,
            MembershipRole.revoked_at.is_(None),
        )
    )
    if existing is not None:
        raise ProvisioningConflictError(
            "This account already has the requested role in the current branch."
        )

    assignment = MembershipRole(
        membership_id=membership.id,
        organization_id=organization_id,
        role_id=role.id,
        branch_id=branch_id,
        granted_by=actor_user_id,
    )
    db.add(assignment)
    db.flush()
    return assignment


def provision_student_identity(
    db: Session,
    *,
    actor_user_id: int,
    organization_id: int,
    branch_id: int,
    user_id: int | None = None,
    email: str | None = None,
    phone: str | None = None,
    password: str | None = None,
    student_id: int | None = None,
    student_code: str | None = None,
    full_name: str | None = None,
) -> dict:
    """Atomically create/link a login account, membership, student profile and student role."""

    _ensure_sqlite_outer_transaction(db)
    _authorize_provisioning(
        db,
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        branch_id=branch_id,
        profile_permission="academic.students.manage",
    )

    user, user_created = _get_or_create_user(
        db,
        user_id=user_id,
        email=email,
        phone=phone,
        password=password,
    )
    membership, membership_created = _get_or_create_membership(
        db,
        user=user,
        organization_id=organization_id,
    )

    student_created = False
    if student_id is not None:
        student = db.scalar(
            select(Student).where(
                Student.id == student_id,
                Student.organization_id == organization_id,
                Student.branch_id == branch_id,
            ).with_for_update()
        )
        if student is None:
            raise ProvisioningNotFoundError(
                "The requested student profile was not found in the current branch."
            )
        if student_code is not None or full_name is not None:
            raise ProvisioningValidationError(
                "Choose an existing student profile or provide details for a new profile, not both."
            )
    else:
        code = (student_code or "").strip()
        name = (full_name or "").strip()
        if not code or not name:
            raise ProvisioningValidationError(
                "A student number and full name are required for a new student profile."
            )
        student = Student(
            organization_id=organization_id,
            branch_id=branch_id,
            student_code=code,
            full_name=name,
            status="active",
        )
        db.add(student)
        db.flush()
        student_created = True

    if student.status != "active":
        raise ProvisioningValidationError("An inactive student profile cannot receive a login role.")

    other_student = db.scalar(
        select(Student).where(
            Student.organization_id == organization_id,
            Student.user_id == user.id,
        )
    )
    if other_student is not None and other_student.id != student.id:
        raise ProvisioningConflictError(
            "This account is already linked to another student profile in the institution."
        )
    if student.user_id is not None and student.user_id != user.id:
        raise ProvisioningConflictError(
            "This student profile is already linked to another login account."
        )

    student.user_id = user.id
    db.flush()
    role = _fixed_system_role(db, role_code="student")
    assignment = _assign_fixed_role(
        db,
        membership=membership,
        role=role,
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        branch_id=branch_id,
    )

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "phone": user.phone,
            "is_active": user.is_active,
        },
        "membership": {
            "id": membership.id,
            "organization_id": membership.organization_id,
            "status": membership.status,
        },
        "student": {
            "id": student.id,
            "student_code": student.student_code,
            "full_name": student.full_name,
            "status": student.status,
        },
        "role": {
            "assignment_id": assignment.id,
            "code": role.code,
            "name": role.name,
            "branch_id": branch_id,
        },
        "created": {
            "user": user_created,
            "membership": membership_created,
            "profile": student_created,
        },
    }


def provision_faculty_identity(
    db: Session,
    *,
    actor_user_id: int,
    organization_id: int,
    branch_id: int,
    user_id: int | None = None,
    email: str | None = None,
    phone: str | None = None,
    password: str | None = None,
    employee_id: int | None = None,
    employee_code: str | None = None,
    full_name: str | None = None,
) -> dict:
    """Atomically create/link a login account, membership, employee profile and faculty role."""

    _ensure_sqlite_outer_transaction(db)
    _authorize_provisioning(
        db,
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        branch_id=branch_id,
        profile_permission="academic.schedule.manage",
    )

    user, user_created = _get_or_create_user(
        db,
        user_id=user_id,
        email=email,
        phone=phone,
        password=password,
    )
    membership, membership_created = _get_or_create_membership(
        db,
        user=user,
        organization_id=organization_id,
    )

    employee_created = False
    if employee_id is not None:
        employee = db.scalar(
            select(Employee).where(
                Employee.id == employee_id,
                Employee.organization_id == organization_id,
                Employee.branch_id == branch_id,
            ).with_for_update()
        )
        if employee is None:
            raise ProvisioningNotFoundError(
                "The requested employee profile was not found in the current branch."
            )
        if employee_code is not None or full_name is not None:
            raise ProvisioningValidationError(
                "Choose an existing employee profile or provide details for a new profile, not both."
            )
    else:
        code = (employee_code or "").strip()
        name = (full_name or "").strip()
        if not code or not name:
            raise ProvisioningValidationError(
                "An employee number and full name are required for a new employee profile."
            )
        employee = Employee(
            organization_id=organization_id,
            branch_id=branch_id,
            employee_code=code,
            full_name=name,
            email=user.email,
            phone=user.phone,
            status="active",
        )
        db.add(employee)
        db.flush()
        employee_created = True

    if employee.status != "active":
        raise ProvisioningValidationError("An inactive employee profile cannot receive a faculty login role.")

    other_employee = db.scalar(
        select(Employee).where(
            Employee.organization_id == organization_id,
            Employee.branch_id == branch_id,
            Employee.user_id == user.id,
        )
    )
    if other_employee is not None and other_employee.id != employee.id:
        raise ProvisioningConflictError(
            "This account is already linked to another employee profile in the current branch."
        )
    if employee.user_id is not None and employee.user_id != user.id:
        raise ProvisioningConflictError(
            "This employee profile is already linked to another login account."
        )

    employee.user_id = user.id
    db.flush()
    role = _fixed_system_role(db, role_code="faculty")
    assignment = _assign_fixed_role(
        db,
        membership=membership,
        role=role,
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        branch_id=branch_id,
    )

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "phone": user.phone,
            "is_active": user.is_active,
        },
        "membership": {
            "id": membership.id,
            "organization_id": membership.organization_id,
            "status": membership.status,
        },
        "employee": {
            "id": employee.id,
            "employee_code": employee.employee_code,
            "full_name": employee.full_name,
            "status": employee.status,
        },
        "role": {
            "assignment_id": assignment.id,
            "code": role.code,
            "name": role.name,
            "branch_id": branch_id,
        },
        "created": {
            "user": user_created,
            "membership": membership_created,
            "profile": employee_created,
        },
    }
