"""Typed identity/application errors used by ports and test scaffolding."""


class IdentityError(Exception):
    """Base class for expected identity-domain/application failures."""


class Unauthenticated(IdentityError):
    """No valid trusted authenticated identity context is available."""


class Forbidden(IdentityError):
    """The caller lacks the required authority or resource scope."""


class NotFoundOrOutOfScope(IdentityError):
    """A resource is absent or outside the caller's visible scope."""


class ValidationFailed(IdentityError):
    """An input or state violates an approved domain invariant."""


class Conflict(IdentityError):
    """The requested state transition conflicts with current state."""


class ChallengeInvalid(IdentityError):
    """A challenge is invalid, mismatched, already used, or otherwise unacceptable."""


class ChallengeExpired(IdentityError):
    """A challenge is expired under an explicitly configured test/policy clock."""


class PolicyUnavailable(IdentityError):
    """A mandatory security policy/provider is missing or not configured."""


class DependencyUnavailable(IdentityError):
    """A required dependency is unavailable."""


class RateLimited(IdentityError):
    """A configured anti-abuse policy denied the operation due to rate limits."""
