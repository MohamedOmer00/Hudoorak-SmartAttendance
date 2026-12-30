from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.modules.accounts.application.account_service import (
    AccountConflictError,
    AccountValidationError,
)
from backend.modules.accounts.application.identity_provisioning_service import (
    ProvisioningConfigurationError,
    ProvisioningConflictError,
    ProvisioningNotFoundError,
    ProvisioningValidationError,
    provision_faculty_identity,
    provision_student_identity,
)
from backend.modules.authorization.application.authorization_service import PermissionDeniedError
from backend.modules.attendance.api import AttendanceAdminPrincipal, _require_admin_permission
from backend.modules.memberships.application.membership_service import (
    MembershipConflictError,
    MembershipNotFoundError,
    MembershipValidationError,
)

router = APIRouter(
    prefix="/api/v1/admin/identity/provisioning",
    tags=["Administration - Atomic Identity Provisioning"],
)


class AccountProvisioningFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int | None = Field(default=None, gt=0)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=20)
    password: str | None = Field(default=None, min_length=12, max_length=1024)

    @model_validator(mode="after")
    def validate_account_source(self):
        if self.user_id is not None:
            if self.email is not None or self.phone is not None or self.password is not None:
                raise ValueError(
                    "عند ربط حساب موجود، لا ترسل بيانات اعتماد جديدة."
                )
            return self

        if self.password is None:
            raise ValueError("كلمة مرور لا تقل عن 12 حرفًا مطلوبة للحساب الجديد.")
        if not self.email and not self.phone:
            raise ValueError("أدخل البريد الإلكتروني أو رقم الهاتف للحساب الجديد.")
        return self


class StudentProvisioningInput(AccountProvisioningFields):
    student_id: int | None = Field(default=None, gt=0)
    student_code: str | None = Field(default=None, min_length=1, max_length=64)
    full_name: str | None = Field(default=None, min_length=2, max_length=200)

    @model_validator(mode="after")
    def validate_student_source(self):
        if self.student_id is not None:
            if self.student_code is not None or self.full_name is not None:
                raise ValueError("اختر سجل طالب موجودًا أو أدخل بيانات سجل جديد.")
        elif not self.student_code or not self.full_name:
            raise ValueError("الرقم الطلابي والاسم الكامل مطلوبان لإنشاء سجل جديد.")
        return self


class FacultyProvisioningInput(AccountProvisioningFields):
    employee_id: int | None = Field(default=None, gt=0)
    employee_code: str | None = Field(default=None, min_length=1, max_length=64)
    full_name: str | None = Field(default=None, min_length=2, max_length=200)

    @model_validator(mode="after")
    def validate_employee_source(self):
        if self.employee_id is not None:
            if self.employee_code is not None or self.full_name is not None:
                raise ValueError("اختر سجل موظف موجودًا أو أدخل بيانات سجل جديد.")
        elif not self.employee_code or not self.full_name:
            raise ValueError("رقم الموظف والاسم الكامل مطلوبان لإنشاء سجل جديد.")
        return self


def _actor_id(actor: AttendanceAdminPrincipal) -> int:
    try:
        actor_id = int(actor.user_id)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Authenticated user identity is invalid.") from exc
    if actor_id < 1:
        raise HTTPException(status_code=401, detail="Authenticated user identity is invalid.")
    return actor_id


def _raise_provisioning_http_error(exc: Exception) -> None:
    if isinstance(exc, PermissionDeniedError):
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if isinstance(exc, (ProvisioningNotFoundError, MembershipNotFoundError)):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, (ProvisioningConflictError, AccountConflictError, MembershipConflictError, IntegrityError)):
        raise HTTPException(
            status_code=409,
            detail="تعارض في الحساب أو السجل الأكاديمي/الوظيفي؛ لم تُحفظ أي تغييرات.",
        ) from exc
    if isinstance(exc, (ProvisioningValidationError, AccountValidationError, MembershipValidationError)):
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if isinstance(exc, ProvisioningConfigurationError):
        raise HTTPException(
            status_code=503,
            detail="إعداد أدوار الهوية غير مكتمل أو غير متطابق مع سياسة النظام.",
        ) from exc
    if isinstance(exc, SQLAlchemyError):
        raise HTTPException(status_code=503, detail="تعذر حفظ عملية ربط الهوية.") from exc
    raise exc


@router.post("/students", status_code=201)
def provision_student_account(
    payload: StudentProvisioningInput,
    actor: AttendanceAdminPrincipal = Depends(
        _require_admin_permission("identity.users.manage")
    ),
):
    try:
        actor_id = _actor_id(actor)
        with SessionLocal.begin() as db:
            result = provision_student_identity(
                db,
                actor_user_id=actor_id,
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                **payload.model_dump(),
            )
        return result
    except (
        PermissionDeniedError,
        ProvisioningNotFoundError,
        ProvisioningConflictError,
        ProvisioningValidationError,
        ProvisioningConfigurationError,
        AccountConflictError,
        AccountValidationError,
        MembershipConflictError,
        MembershipNotFoundError,
        MembershipValidationError,
        IntegrityError,
        SQLAlchemyError,
    ) as exc:
        _raise_provisioning_http_error(exc)


@router.post("/faculty", status_code=201)
def provision_faculty_account(
    payload: FacultyProvisioningInput,
    actor: AttendanceAdminPrincipal = Depends(
        _require_admin_permission("identity.users.manage")
    ),
):
    try:
        actor_id = _actor_id(actor)
        with SessionLocal.begin() as db:
            result = provision_faculty_identity(
                db,
                actor_user_id=actor_id,
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                **payload.model_dump(),
            )
        return result
    except (
        PermissionDeniedError,
        ProvisioningNotFoundError,
        ProvisioningConflictError,
        ProvisioningValidationError,
        ProvisioningConfigurationError,
        AccountConflictError,
        AccountValidationError,
        MembershipConflictError,
        MembershipNotFoundError,
        MembershipValidationError,
        IntegrityError,
        SQLAlchemyError,
    ) as exc:
        _raise_provisioning_http_error(exc)
