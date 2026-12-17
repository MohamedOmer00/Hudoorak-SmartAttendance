"""Explicit composition for the persistence-backed identity request runtime."""
from __future__ import annotations

from datetime import datetime
from typing import Callable

from backend.modules.identity.api.dependencies import IdentityRequestRuntime, SessionCredentialExtractor
from backend.modules.identity.infrastructure.sqlalchemy_session_adapters import SqlAlchemyIdentityRequestPortsFactory
from backend.modules.identity.ports.repositories import IdentityPersistenceUnitOfWorkPort


def create_sqlalchemy_identity_request_runtime(
    *,
    credential_extractor: SessionCredentialExtractor,
    unit_of_work_factory: Callable[[], IdentityPersistenceUnitOfWorkPort],
    clock: Callable[[], datetime] | None = None,
) -> IdentityRequestRuntime:
    """Compose real same-UoW adapters without selecting HTTP credential policy."""
    if credential_extractor is None or unit_of_work_factory is None:
        raise ValueError("An explicit credential extractor and UnitOfWork factory are required.")
    ports_factory = (
        SqlAlchemyIdentityRequestPortsFactory(clock)
        if clock is not None
        else SqlAlchemyIdentityRequestPortsFactory()
    )
    return IdentityRequestRuntime(
        credential_extractor=credential_extractor,
        request_ports_factory=ports_factory,
        unit_of_work_factory=unit_of_work_factory,
    )
