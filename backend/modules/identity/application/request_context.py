"""Resolve a trusted, single-Membership subject from server-side identity ports.

This module contains no HTTP, database or framework dependencies. Credential
validation is delegated to a SessionAuthenticatorPort, and Membership state is
reloaded through MembershipContextPort on every invocation.
"""
from __future__ import annotations

from backend.modules.identity.domain.errors import Forbidden, Unauthenticated
from backend.modules.identity.domain.value_objects import (
    ActiveMembershipContext,
    AuthenticatedSessionContext,
    AuthorizationSubject,
    SessionCredential,
    SessionDescriptor,
    ScopeKind,
    SessionPrincipal,
    UserPrincipal,
)
from backend.modules.identity.ports.contracts import (
    MembershipContextPort,
    SessionAuthenticatorPort,
)


def resolve_authenticated_session_context(
    credential: SessionCredential,
    *,
    session_authenticator: SessionAuthenticatorPort,
) -> AuthenticatedSessionContext:
    """Authenticate a User/Session without requiring tenant Membership selection.

    This boundary is intended only for self-scoped identity operations such as
    membership selection and the user's own session inventory. It does not bind
    tenant context and does not authorize access to institution-scoped resources.
    """
    if not isinstance(credential, SessionCredential):
        raise Unauthenticated("A valid session credential is required.")

    descriptor = session_authenticator.authenticate(credential)
    if descriptor is None or not isinstance(descriptor, SessionDescriptor):
        raise Unauthenticated("The session is invalid, expired or revoked.")
    try:
        return AuthenticatedSessionContext(
            user=UserPrincipal(
                user_id=descriptor.user_id,
                assurance_context=descriptor.assurance_context,
            ),
            session=SessionPrincipal(
                session_id=descriptor.session_id,
                user_id=descriptor.user_id,
                active_membership_id=descriptor.active_membership_id,
                context_version=descriptor.context_version,
            ),
        )
    except (TypeError, ValueError, AttributeError) as exc:
        raise Unauthenticated("The session is invalid, expired or revoked.") from exc


def resolve_request_authorization_subject(
    credential: SessionCredential,
    *,
    session_authenticator: SessionAuthenticatorPort,
    membership_context: MembershipContextPort,
) -> AuthorizationSubject:
    """Authenticate the HTTP credential and reload its selected Membership.

    The session authenticator MUST validate the credential against authoritative,
    revocable server-side session state and return the current descriptor. It must
    never build the descriptor from client-supplied User/Membership/scope claims.

    The Membership port MUST perform an authoritative read and enforce ownership,
    lifecycle state, Organization status and the exact Branch->Organization link.
    """
    if not isinstance(credential, SessionCredential):
        raise Unauthenticated("A valid session credential is required.")

    descriptor = session_authenticator.authenticate(credential)
    if descriptor is None or not isinstance(descriptor, SessionDescriptor):
        raise Unauthenticated("The session is invalid, expired or revoked.")

    selected_membership_id = descriptor.active_membership_id
    if selected_membership_id is None:
        raise Forbidden("A Membership context must be selected for this operation.")

    # Both lookup keys come only from the validated server-side Session descriptor.
    # No request parameter or header can override the User or selected Membership.
    membership = membership_context.resolve_active(
        descriptor.user_id.value,
        selected_membership_id.value,
    )
    if not isinstance(membership, ActiveMembershipContext):
        raise Forbidden("The selected Membership context is invalid.")
    if membership.scope.kind not in (ScopeKind.ORGANIZATION, ScopeKind.BRANCH):
        # Platform authority is a separate principal path, never a Membership scope.
        raise Forbidden("Platform scope cannot be established through a Membership.")

    try:
        return AuthorizationSubject(
            user=UserPrincipal(
                user_id=descriptor.user_id,
                assurance_context=descriptor.assurance_context,
            ),
            session=SessionPrincipal(
                session_id=descriptor.session_id,
                user_id=descriptor.user_id,
                active_membership_id=selected_membership_id,
                context_version=descriptor.context_version,
            ),
            membership=membership,
        )
    except (TypeError, ValueError, AttributeError) as exc:
        # Do not disclose whether a foreign or inconsistent Membership exists.
        raise Forbidden("The selected Membership context is invalid.") from exc
