"""Issue high-entropy opaque session credentials and derive storage-only digests."""
from __future__ import annotations

import hashlib
import secrets

from backend.modules.identity.domain.value_objects import (
    SessionCredential,
    SessionCredentialDigest,
)


def issue_session_credential() -> tuple[SessionCredential, SessionCredentialDigest]:
    """Return a 256-bit random client secret and its SHA-256 persistence verifier."""
    credential = SessionCredential(secrets.token_urlsafe(32))
    return credential, digest_session_credential(credential)


def digest_session_credential(
    credential: SessionCredential,
) -> SessionCredentialDigest:
    if not isinstance(credential, SessionCredential):
        raise TypeError("A SessionCredential value object is required.")
    digest = hashlib.sha256(credential.value.encode("utf-8")).digest()
    return SessionCredentialDigest(digest)
