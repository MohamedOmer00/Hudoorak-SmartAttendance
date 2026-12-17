"""SQLAlchemy 2.x adapters for the identity persistence repository ports."""
from __future__ import annotations

from datetime import datetime
from typing import Sequence
from uuid import uuid4

from sqlalchemy import and_, exists, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.modules.identity.domain.errors import Conflict, ValidationFailed
from backend.modules.identity.domain.records import (
    IdentitySessionRecord,
    MembershipRecord,
    NewIdentitySession,
    NewMembership,
    NewUser,
    NewUserContact,
    UserAuthenticationRecord,
    UserContactRecord,
    UserRecord,
)
from backend.modules.identity.domain.value_objects import (
    OpaqueReference,
    PasswordHash,
    SessionCredentialDigest,
)
from backend.modules.identity.infrastructure.sqlalchemy_mapping import (
    integer_reference,
    parse_positive_integer_reference,
    parse_uuid_reference,
    uuid_reference,
)
# Initialize the shared model package first; it registers the identity mappings on Base.metadata.
import backend.models  # noqa: F401
from backend.modules.identity.infrastructure.sqlalchemy_models import (
    IdentitySession,
    Membership,
    User,
    UserContact,
)
from backend.models.branch import Branch
from backend.models.organization import Organization


def _aware(value: datetime, field_name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValidationFailed(f"{field_name} must be timezone-aware.")
    return value


def _constraint_name(exc: IntegrityError) -> str | None:
    return getattr(getattr(exc.orig, "diag", None), "constraint_name", None)


def _sqlstate(exc: IntegrityError) -> str | None:
    return getattr(exc.orig, "sqlstate", None)


def _translate_integrity_error(exc: IntegrityError) -> None:
    constraint = _constraint_name(exc)
    state = _sqlstate(exc)
    if constraint == "excl_memberships_user_org_scope":
        raise Conflict("The requested Membership scope overlaps an existing active scope.") from exc
    if constraint in {
        "uq_user_contacts_verified_email",
        "uq_user_contacts_verified_phone",
    }:
        raise Conflict("The verified contact value is already claimed.") from exc
    if constraint == "uq_user_contacts_primary_per_channel":
        raise Conflict("A primary contact already exists for this User and channel.") from exc
    if constraint == "uq_identity_sessions_credential_hash":
        raise Conflict("The session credential digest already exists.") from exc
    if state == "23503" and constraint in {
        "fk_memberships_user",
        "fk_memberships_organization",
        "fk_memberships_branch_same_organization",
        "fk_identity_sessions_user",
        "fk_identity_sessions_selected_membership_same_user",
        "fk_user_contacts_user",
    }:
        raise ValidationFailed("A referenced identity or institutional record is unavailable.") from exc
    if state == "23514" and constraint in {
        "ck_users_status",
        "ck_users_active_requires_activation",
        "ck_users_closed_timestamp",
        "ck_memberships_status",
        "ck_memberships_ended_timestamp",
        "ck_memberships_suspended_timestamp",
        "ck_identity_sessions_context_version_positive",
        "ck_identity_sessions_assurance_context_nonempty",
        "ck_identity_sessions_credential_hash_sha256_length",
        "ck_identity_sessions_expiry_after_creation",
        "ck_identity_sessions_revocation_state",
        "ck_identity_sessions_status",
        "ck_user_contacts_channel",
        "ck_user_contacts_primary_must_be_verified_current",
    }:
        raise ValidationFailed("The requested identity state violates a persistence invariant.") from exc
    raise exc


def _user_record(row: User) -> UserRecord:
    return UserRecord(
        user_id=uuid_reference(row.id),
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
        activated_at=row.activated_at,
        closed_at=row.closed_at,
    )


def _user_auth_record(row: User) -> UserAuthenticationRecord:
    return UserAuthenticationRecord(
        user_id=uuid_reference(row.id),
        status=row.status,
        password_hash=PasswordHash(row.password_hash) if row.password_hash is not None else None,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _membership_record(row: Membership) -> MembershipRecord:
    return MembershipRecord(
        membership_id=uuid_reference(row.id),
        user_id=uuid_reference(row.user_id),
        organization_id=integer_reference(row.organization_id),
        branch_id=integer_reference(row.branch_id) if row.branch_id is not None else None,
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
        started_at=row.started_at,
        ended_at=row.ended_at,
        suspended_at=row.suspended_at,
        ended_reason=row.ended_reason,
    )


def _session_record(row: IdentitySession) -> IdentitySessionRecord:
    return IdentitySessionRecord(
        session_id=uuid_reference(row.id),
        user_id=uuid_reference(row.user_id),
        assurance_context=row.assurance_context,
        active_membership_id=(
            uuid_reference(row.active_membership_id)
            if row.active_membership_id is not None
            else None
        ),
        context_version=row.context_version,
        status=row.status,
        created_at=row.created_at,
        last_seen_at=row.last_seen_at,
        expires_at=row.expires_at,
        revoked_at=row.revoked_at,
        device_summary=row.device_summary,
        rotated_at=row.rotated_at,
    )


def _contact_record(row: UserContact) -> UserContactRecord:
    return UserContactRecord(
        contact_id=uuid_reference(row.id),
        user_id=uuid_reference(row.user_id),
        channel=row.channel,
        value_raw=row.value_raw,
        value_normalized=row.value_normalized,
        verified_at=row.verified_at,
        is_primary=row.is_primary,
        created_at=row.created_at,
        updated_at=row.updated_at,
        retired_at=row.retired_at,
    )


class _Repository:
    def __init__(self, session: Session) -> None:
        self._session = session


class SqlAlchemyUserRepository(_Repository):
    def get_by_id(self, user_id: OpaqueReference) -> UserRecord | None:
        row = self._session.get(User, parse_uuid_reference(user_id))
        return _user_record(row) if row is not None else None

    def get_for_authentication(
        self, user_id: OpaqueReference
    ) -> UserAuthenticationRecord | None:
        row = self._session.get(User, parse_uuid_reference(user_id))
        return _user_auth_record(row) if row is not None else None

    def add(self, new_user: NewUser) -> UserRecord:
        row = User(id=uuid4(), password_hash=new_user.password_hash.value if new_user.password_hash else None)
        try:
            with self._session.begin_nested():
                self._session.add(row)
                self._session.flush()
        except IntegrityError as exc:
            _translate_integrity_error(exc)
        return _user_record(row)

    def transition_status(
        self,
        user_id: OpaqueReference,
        expected_status: str,
        new_status: str,
        changed_at: datetime,
    ) -> UserRecord | None:
        changed_at = _aware(changed_at, "changed_at")
        allowed_transitions = {
            "pending": {"active", "suspended", "closed"},
            "active": {"suspended", "closed"},
            "suspended": {"active", "closed"},
            "closed": set(),
        }
        if expected_status not in allowed_transitions or new_status not in allowed_transitions[expected_status]:
            raise ValidationFailed("The requested User lifecycle transition is not allowed.")
        identity = parse_uuid_reference(user_id)
        locked_user = self._session.scalar(
            select(User).where(
                User.id == identity,
                User.status == expected_status,
            ).with_for_update()
        )
        if locked_user is None:
            return None
        statement = update(User).where(
            User.id == identity,
            User.status == expected_status,
        )
        if new_status == "active":
            has_verified_contact = exists(
                select(UserContact.id).where(
                    UserContact.user_id == User.id,
                    UserContact.verified_at.is_not(None),
                    UserContact.retired_at.is_(None),
                )
            )
            statement = statement.where(has_verified_contact)
        values = {
            "status": new_status,
            "closed_at": changed_at if new_status == "closed" else None,
        }
        if new_status == "active":
            values["activated_at"] = func.coalesce(User.activated_at, changed_at)
        result = self._session.execute(statement.values(**values).returning(User))
        row = result.scalar_one_or_none()
        if row is None:
            return None
        if new_status in {"suspended", "closed"}:
            # Security invariant: deactivation and session revocation share this UoW.
            self._session.execute(
                update(IdentitySession)
                .where(
                    IdentitySession.user_id == identity,
                    IdentitySession.status == "active",
                )
                .values(status="revoked", revoked_at=changed_at)
            )
        return _user_record(row)


class SqlAlchemyMembershipRepository(_Repository):
    def list_for_user(self, user_id: OpaqueReference) -> Sequence[MembershipRecord]:
        identity = parse_uuid_reference(user_id)
        rows = self._session.scalars(
            select(Membership)
            .where(Membership.user_id == identity)
            .order_by(Membership.created_at, Membership.id)
        ).all()
        return tuple(_membership_record(row) for row in rows)

    def get_for_user(
        self, user_id: OpaqueReference, membership_id: OpaqueReference
    ) -> MembershipRecord | None:
        row = self._session.scalar(
            select(Membership).where(
                Membership.user_id == parse_uuid_reference(user_id),
                Membership.id == parse_uuid_reference(membership_id),
            )
        )
        return _membership_record(row) if row is not None else None

    def get_eligible_for_user(
        self, user_id: OpaqueReference, membership_id: OpaqueReference
    ) -> MembershipRecord | None:
        statement = (
            select(Membership)
            .join(User, User.id == Membership.user_id)
            .join(Organization, Organization.id == Membership.organization_id)
            .outerjoin(
                Branch,
                and_(
                    Branch.organization_id == Membership.organization_id,
                    Branch.id == Membership.branch_id,
                ),
            )
            .where(
                Membership.user_id == parse_uuid_reference(user_id),
                Membership.id == parse_uuid_reference(membership_id),
                Membership.status == "active",
                User.status == "active",
                Organization.status == "active",
                or_(Membership.branch_id.is_(None), Branch.status == "active"),
            )
        )
        row = self._session.scalar(statement)
        return _membership_record(row) if row is not None else None

    def add(self, new_membership: NewMembership) -> MembershipRecord:
        organization_id = parse_positive_integer_reference(new_membership.organization_id)
        branch_id = (
            parse_positive_integer_reference(new_membership.branch_id)
            if new_membership.branch_id is not None
            else None
        )
        user_uuid = parse_uuid_reference(new_membership.user_id)
        user_status = self._session.scalar(
            select(User.status).where(User.id == user_uuid).with_for_update()
        )
        if user_status not in {"pending", "active"}:
            raise ValidationFailed("Memberships can be created only for pending or active Users.")
        organization_status = self._session.scalar(
            select(Organization.status).where(Organization.id == organization_id)
        )
        if organization_status != "active":
            raise ValidationFailed("Membership requires an active Organization.")
        if branch_id is not None:
            branch_status = self._session.scalar(
                select(Branch.status).where(
                    Branch.id == branch_id,
                    Branch.organization_id == organization_id,
                )
            )
            if branch_status != "active":
                raise ValidationFailed("Branch Membership requires an active Branch in the selected Organization.")

        row = Membership(
            id=uuid4(),
            user_id=user_uuid,
            organization_id=organization_id,
            branch_id=branch_id,
            status="active",
        )
        try:
            with self._session.begin_nested():
                self._session.add(row)
                self._session.flush()
        except IntegrityError as exc:
            _translate_integrity_error(exc)
        return _membership_record(row)

    def transition_status(
        self,
        user_id: OpaqueReference,
        membership_id: OpaqueReference,
        expected_status: str,
        new_status: str,
        changed_at: datetime,
        ended_reason: str | None = None,
    ) -> MembershipRecord | None:
        changed_at = _aware(changed_at, "changed_at")
        allowed_transitions = {
            "active": {"suspended", "ended"},
            "suspended": {"active", "ended"},
            "ended": {"active"},
        }
        if expected_status not in allowed_transitions or new_status not in allowed_transitions[expected_status]:
            raise ValidationFailed("The requested Membership lifecycle transition is not allowed.")
        values = {
            "status": new_status,
            "suspended_at": changed_at if new_status == "suspended" else None,
            "ended_at": changed_at if new_status == "ended" else None,
            "ended_reason": ended_reason if new_status == "ended" else None,
        }
        statement = (
            update(Membership)
            .where(
                Membership.user_id == parse_uuid_reference(user_id),
                Membership.id == parse_uuid_reference(membership_id),
                Membership.status == expected_status,
            )
            .values(**values)
            .returning(Membership)
        )
        try:
            with self._session.begin_nested():
                row = self._session.execute(statement).scalar_one_or_none()
                self._session.flush()
        except IntegrityError as exc:
            _translate_integrity_error(exc)
        return _membership_record(row) if row is not None else None


class SqlAlchemyIdentitySessionRepository(_Repository):
    def add(self, new_session: NewIdentitySession) -> IdentitySessionRecord:
        user_uuid = parse_uuid_reference(new_session.user_id)
        user_locked = self._session.scalar(
            select(User.id).where(
                User.id == user_uuid,
                User.status == "active",
            ).with_for_update()
        )
        if user_locked is None:
            raise ValidationFailed("Only an active User may create an identity Session.")

        membership_uuid = (
            parse_uuid_reference(new_session.active_membership_id)
            if new_session.active_membership_id is not None
            else None
        )
        if membership_uuid is not None:
            eligible_membership = self._session.scalar(
                select(Membership.id)
                .join(Organization, Organization.id == Membership.organization_id)
                .outerjoin(
                    Branch,
                    and_(
                        Branch.organization_id == Membership.organization_id,
                        Branch.id == Membership.branch_id,
                    ),
                )
                .where(
                    Membership.id == membership_uuid,
                    Membership.user_id == user_uuid,
                    Membership.status == "active",
                    Organization.status == "active",
                    or_(Membership.branch_id.is_(None), Branch.status == "active"),
                )
                .with_for_update(of=Membership)
            )
            if eligible_membership is None:
                raise ValidationFailed("A Session may select only an eligible active Membership owned by its User.")

        row = IdentitySession(
            id=uuid4(),
            user_id=user_uuid,
            credential_hash=new_session.credential_digest.value,
            assurance_context=new_session.assurance_context,
            active_membership_id=membership_uuid,
            expires_at=_aware(new_session.expires_at, "expires_at"),
            device_summary=new_session.device_summary,
            status="active",
            context_version=1,
        )
        try:
            with self._session.begin_nested():
                self._session.add(row)
                self._session.flush()
        except IntegrityError as exc:
            _translate_integrity_error(exc)
        return _session_record(row)

    def get_active_by_digest(
        self, digest: SessionCredentialDigest, now: datetime
    ) -> IdentitySessionRecord | None:
        now = _aware(now, "now")
        row = self._session.scalar(
            select(IdentitySession)
            .join(User, User.id == IdentitySession.user_id)
            .where(
                IdentitySession.credential_hash == digest.value,
                IdentitySession.status == "active",
                IdentitySession.expires_at > now,
                User.status == "active",
            )
        )
        return _session_record(row) if row is not None else None

    def get_for_user(
        self, user_id: OpaqueReference, session_id: OpaqueReference
    ) -> IdentitySessionRecord | None:
        row = self._session.scalar(
            select(IdentitySession).where(
                IdentitySession.user_id == parse_uuid_reference(user_id),
                IdentitySession.id == parse_uuid_reference(session_id),
            )
        )
        return _session_record(row) if row is not None else None

    def compare_and_set_membership_context(
        self,
        user_id: OpaqueReference,
        session_id: OpaqueReference,
        expected_context_version: int,
        membership_id: OpaqueReference | None,
        changed_at: datetime,
    ) -> IdentitySessionRecord | None:
        changed_at = _aware(changed_at, "changed_at")
        if (
            isinstance(expected_context_version, bool)
            or not isinstance(expected_context_version, int)
            or expected_context_version < 1
        ):
            raise ValidationFailed("Expected context version must be a positive integer.")
        user_uuid = parse_uuid_reference(user_id)
        session_uuid = parse_uuid_reference(session_id)
        membership_uuid = (
            parse_uuid_reference(membership_id) if membership_id is not None else None
        )

        eligible_membership = exists(
            select(Membership.id)
            .join(Organization, Organization.id == Membership.organization_id)
            .outerjoin(
                Branch,
                and_(
                    Branch.organization_id == Membership.organization_id,
                    Branch.id == Membership.branch_id,
                ),
            )
            .where(
                Membership.id == membership_uuid,
                Membership.user_id == user_uuid,
                Membership.status == "active",
                Organization.status == "active",
                or_(Membership.branch_id.is_(None), Branch.status == "active"),
            )
        ) if membership_uuid is not None else None

        active_user = exists(
            select(User.id).where(
                User.id == user_uuid,
                User.status == "active",
            )
        )
        statement = update(IdentitySession).where(
            IdentitySession.id == session_uuid,
            IdentitySession.user_id == user_uuid,
            IdentitySession.status == "active",
            IdentitySession.expires_at > changed_at,
            IdentitySession.context_version == expected_context_version,
            IdentitySession.active_membership_id.is_distinct_from(membership_uuid),
            active_user,
        )
        if eligible_membership is not None:
            statement = statement.where(eligible_membership)
        values = {
            "active_membership_id": membership_uuid,
            "context_version": expected_context_version + 1,
        }
        row = self._session.execute(
            statement.values(**values).returning(IdentitySession)
        ).scalar_one_or_none()
        return _session_record(row) if row is not None else None

    def list_active_for_user(
        self, user_id: OpaqueReference, now: datetime
    ) -> Sequence[IdentitySessionRecord]:
        now = _aware(now, "now")
        rows = self._session.scalars(
            select(IdentitySession)
            .where(
                IdentitySession.user_id == parse_uuid_reference(user_id),
                IdentitySession.status == "active",
                IdentitySession.expires_at > now,
            )
            .order_by(IdentitySession.created_at, IdentitySession.id)
        ).all()
        return tuple(_session_record(row) for row in rows)

    def rotate_credential(
        self,
        user_id: OpaqueReference,
        session_id: OpaqueReference,
        expected_digest: SessionCredentialDigest,
        replacement_digest: SessionCredentialDigest,
        rotated_at: datetime,
    ) -> IdentitySessionRecord | None:
        rotated_at = _aware(rotated_at, "rotated_at")
        if not isinstance(expected_digest, SessionCredentialDigest) or not isinstance(
            replacement_digest, SessionCredentialDigest
        ):
            raise ValidationFailed("Typed session credential digests are required.")
        if expected_digest.value == replacement_digest.value:
            raise ValidationFailed("A rotated session credential must use a new digest.")
        statement = (
            update(IdentitySession)
            .where(
                IdentitySession.user_id == parse_uuid_reference(user_id),
                IdentitySession.id == parse_uuid_reference(session_id),
                IdentitySession.credential_hash == expected_digest.value,
                IdentitySession.status == "active",
                IdentitySession.expires_at > rotated_at,
            )
            .values(
                credential_hash=replacement_digest.value,
                rotated_at=rotated_at,
            )
            .returning(IdentitySession)
        )
        try:
            with self._session.begin_nested():
                row = self._session.execute(statement).scalar_one_or_none()
                self._session.flush()
        except IntegrityError as exc:
            _translate_integrity_error(exc)
        return _session_record(row) if row is not None else None

    def touch_active(
        self, user_id: OpaqueReference, session_id: OpaqueReference, seen_at: datetime
    ) -> bool:
        seen_at = _aware(seen_at, "seen_at")
        result = self._session.execute(
            update(IdentitySession)
            .where(
                IdentitySession.user_id == parse_uuid_reference(user_id),
                IdentitySession.id == parse_uuid_reference(session_id),
                IdentitySession.status == "active",
                IdentitySession.expires_at > seen_at,
                exists(
                    select(User.id).where(
                        User.id == IdentitySession.user_id,
                        User.status == "active",
                    )
                ),
            )
            .values(last_seen_at=seen_at)
        )
        return result.rowcount == 1

    def revoke_for_user(
        self, user_id: OpaqueReference, session_id: OpaqueReference, revoked_at: datetime
    ) -> bool:
        revoked_at = _aware(revoked_at, "revoked_at")
        result = self._session.execute(
            update(IdentitySession)
            .where(
                IdentitySession.user_id == parse_uuid_reference(user_id),
                IdentitySession.id == parse_uuid_reference(session_id),
                IdentitySession.status == "active",
            )
            .values(status="revoked", revoked_at=revoked_at)
        )
        return result.rowcount == 1

    def revoke_all_for_user(
        self,
        user_id: OpaqueReference,
        revoked_at: datetime,
        except_session_id: OpaqueReference | None = None,
    ) -> int:
        revoked_at = _aware(revoked_at, "revoked_at")
        statement = update(IdentitySession).where(
            IdentitySession.user_id == parse_uuid_reference(user_id),
            IdentitySession.status == "active",
        )
        if except_session_id is not None:
            statement = statement.where(
                IdentitySession.id != parse_uuid_reference(except_session_id)
            )
        result = self._session.execute(
            statement.values(status="revoked", revoked_at=revoked_at)
        )
        return int(result.rowcount or 0)


class SqlAlchemyUserContactRepository(_Repository):
    def add_pending(self, new_contact: NewUserContact) -> UserContactRecord:
        user_status = self._session.scalar(
            select(User.status)
            .where(User.id == parse_uuid_reference(new_contact.user_id))
            .with_for_update()
        )
        if user_status not in {"pending", "active", "suspended"}:
            raise ValidationFailed("Contacts cannot be added to a missing or closed User.")
        row = UserContact(
            id=uuid4(),
            user_id=parse_uuid_reference(new_contact.user_id),
            channel=new_contact.channel,
            value_raw=new_contact.value_raw,
            value_normalized=new_contact.value_normalized,
            verified_at=None,
            is_primary=False,
        )
        try:
            with self._session.begin_nested():
                self._session.add(row)
                self._session.flush()
        except IntegrityError as exc:
            _translate_integrity_error(exc)
        return _contact_record(row)

    def list_for_user(
        self, user_id: OpaqueReference, channel: str | None = None
    ) -> Sequence[UserContactRecord]:
        if channel is not None and channel not in {"email", "phone"}:
            raise ValidationFailed("Contact channel must be email or phone.")
        statement = select(UserContact).where(
            UserContact.user_id == parse_uuid_reference(user_id)
        )
        if channel is not None:
            statement = statement.where(UserContact.channel == channel)
        rows = self._session.scalars(
            statement.order_by(UserContact.created_at, UserContact.id)
        ).all()
        return tuple(_contact_record(row) for row in rows)

    def claim_verified(
        self,
        user_id: OpaqueReference,
        contact_id: OpaqueReference,
        normalized_value: str,
        verified_at: datetime,
    ) -> UserContactRecord | None:
        verified_at = _aware(verified_at, "verified_at")
        if not isinstance(normalized_value, str) or not normalized_value or normalized_value != normalized_value.strip():
            raise ValidationFailed("Normalized contact value must be a non-empty trimmed string.")
        if len(normalized_value) > 320:
            raise ValidationFailed("Normalized contact value must be at most 320 characters.")
        user_uuid = parse_uuid_reference(user_id)
        user_locked = self._session.scalar(
            select(User).where(User.id == user_uuid).with_for_update()
        )
        if user_locked is None or user_locked.status == "closed":
            return None
        statement = (
            update(UserContact)
            .where(
                UserContact.user_id == user_uuid,
                UserContact.id == parse_uuid_reference(contact_id),
                UserContact.verified_at.is_(None),
                UserContact.retired_at.is_(None),
            )
            .values(value_normalized=normalized_value, verified_at=verified_at)
            .returning(UserContact)
        )
        try:
            with self._session.begin_nested():
                row = self._session.execute(statement).scalar_one_or_none()
                self._session.flush()
        except IntegrityError as exc:
            _translate_integrity_error(exc)
        return _contact_record(row) if row is not None else None

    def set_primary(
        self, user_id: OpaqueReference, channel: str, contact_id: OpaqueReference
    ) -> UserContactRecord | None:
        if channel not in {"email", "phone"}:
            raise ValidationFailed("Contact channel must be email or phone.")
        user_uuid = parse_uuid_reference(user_id)
        contact_uuid = parse_uuid_reference(contact_id)
        user_exists = self._session.scalar(
            select(User.id).where(User.id == user_uuid).with_for_update()
        )
        if user_exists is None:
            return None
        target = self._session.scalar(
            select(UserContact)
            .where(
                UserContact.id == contact_uuid,
                UserContact.user_id == user_uuid,
                UserContact.channel == channel,
                UserContact.verified_at.is_not(None),
                UserContact.retired_at.is_(None),
            )
            .with_for_update()
        )
        if target is None:
            return None
        try:
            with self._session.begin_nested():
                self._session.execute(
                    update(UserContact)
                    .where(
                        UserContact.user_id == user_uuid,
                        UserContact.channel == channel,
                        UserContact.is_primary.is_(True),
                        UserContact.id != contact_uuid,
                    )
                    .values(is_primary=False)
                )
                updated = self._session.execute(
                    update(UserContact)
                    .where(UserContact.id == contact_uuid, UserContact.user_id == user_uuid)
                    .values(is_primary=True)
                    .returning(UserContact)
                ).scalar_one()
                self._session.flush()
        except IntegrityError as exc:
            _translate_integrity_error(exc)
        return _contact_record(updated)

    def retire(
        self, user_id: OpaqueReference, contact_id: OpaqueReference, retired_at: datetime
    ) -> bool:
        retired_at = _aware(retired_at, "retired_at")
        user_uuid = parse_uuid_reference(user_id)
        contact_uuid = parse_uuid_reference(contact_id)
        user = self._session.scalar(
            select(User).where(User.id == user_uuid).with_for_update()
        )
        if user is None:
            return False
        target = self._session.scalar(
            select(UserContact)
            .where(
                UserContact.id == contact_uuid,
                UserContact.user_id == user_uuid,
                UserContact.retired_at.is_(None),
            )
            .with_for_update()
        )
        if target is None:
            return False
        if target.verified_at is not None and user.status == "active":
            remaining = self._session.scalar(
                select(func.count(UserContact.id)).where(
                    UserContact.user_id == user_uuid,
                    UserContact.id != contact_uuid,
                    UserContact.verified_at.is_not(None),
                    UserContact.retired_at.is_(None),
                )
            )
            if not remaining:
                raise ValidationFailed("An active User must retain at least one verified current contact.")
        result = self._session.execute(
            update(UserContact)
            .where(
                UserContact.id == contact_uuid,
                UserContact.user_id == user_uuid,
                UserContact.retired_at.is_(None),
            )
            .values(retired_at=retired_at, is_primary=False)
        )
        return result.rowcount == 1
