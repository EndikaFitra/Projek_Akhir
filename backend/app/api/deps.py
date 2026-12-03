"""Shared FastAPI dependencies: current user and role guards (docs/API_SPEC.md § 2)."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import InvalidTokenError, decode_access_token
from app.db.session import get_db, get_sessionmaker
from app.models.enums import UserRole
from app.models.user import User
from app.services import auth as auth_service
from app.services.rag_pipeline import PipelineProvider, get_pipeline_provider

bearer_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[AsyncSession, Depends(get_db)]
"""Request-scoped database session."""

AppSettings = Annotated[Settings, Depends(get_settings)]
"""Process settings (cached)."""

BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


async def get_current_user(
    credentials: BearerCredentials,
    session: DbSession,
    settings: AppSettings,
) -> User:
    """Resolve the bearer access token to an active user.

    Raises:
        UnauthorizedError: Missing/invalid token, unknown user or inactive account.
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError()
    try:
        user_id = decode_access_token(credentials.credentials, settings)
    except InvalidTokenError as exc:
        raise UnauthorizedError() from exc
    user = await auth_service.get_user(session, user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
"""Authenticated, active user."""


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Session factory for work that outlives the request (SSE streaming)."""
    return get_sessionmaker()


SessionFactory = Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)]
"""Factory of independent sessions, overridable in tests."""

PipelineProviderDep = Annotated[PipelineProvider, Depends(get_pipeline_provider)]
"""Process-wide RAG pipeline cache, overridable in tests."""


def require_role(*roles: UserRole) -> Callable[..., Awaitable[User]]:
    """Dependency factory: allow only the given roles, else 403.

    Usage: ``user: Annotated[User, Depends(require_role(UserRole.ADMIN))]``.
    """

    async def dependency(user: CurrentUser) -> User:
        if user.role not in roles:
            raise ForbiddenError()
        return user

    return dependency
