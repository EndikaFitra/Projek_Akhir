"""Authentication service: login, token rotation, logout, password and admin seed."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.errors import InvalidCredentialsError, InvalidPasswordError, InvalidRefreshTokenError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.enums import UserRole
from app.models.user import User
from app.repositories import refresh_tokens, users

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class TokenPair:
    """Raw tokens handed to the client (refresh token is never stored raw)."""

    access_token: str
    refresh_token: str


async def _issue_tokens(session: AsyncSession, user: User, settings: Settings) -> TokenPair:
    access = create_access_token(user.id, settings)
    raw_refresh, token_hash = generate_refresh_token()
    expires_at = datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    await refresh_tokens.create(
        session, user_id=user.id, token_hash=token_hash, expires_at=expires_at
    )
    await session.commit()
    return TokenPair(access_token=access, refresh_token=raw_refresh)


async def login(
    session: AsyncSession, *, email: str, password: str, settings: Settings
) -> tuple[User, TokenPair]:
    """Verify credentials, stamp `last_login_at` and issue a fresh token pair.

    Raises:
        InvalidCredentialsError: Unknown email, wrong password or inactive account.
    """
    user = await users.get_by_email(session, email)
    if user is None or not user.is_active:
        raise InvalidCredentialsError()
    if not await run_in_threadpool(verify_password, password, user.password_hash):
        raise InvalidCredentialsError()
    user.last_login_at = datetime.now(UTC)
    logger.info("auth.login", user_id=str(user.id))
    return user, await _issue_tokens(session, user, settings)


async def refresh(
    session: AsyncSession, *, raw_token: str, settings: Settings
) -> tuple[User, TokenPair]:
    """Rotate ``raw_token``: revoke it and issue a new pair.

    Raises:
        InvalidRefreshTokenError: Unknown, revoked, expired token or inactive user.
    """
    token = await refresh_tokens.get_by_hash(session, hash_refresh_token(raw_token))
    now = datetime.now(UTC)
    if token is None or token.revoked_at is not None or token.expires_at <= now:
        raise InvalidRefreshTokenError()
    user = await users.get_by_id(session, token.user_id)
    if user is None or not user.is_active:
        raise InvalidRefreshTokenError()
    await refresh_tokens.revoke(session, token, now=now)
    return user, await _issue_tokens(session, user, settings)


async def logout(session: AsyncSession, *, raw_token: str) -> None:
    """Revoke ``raw_token`` if it exists (always succeeds, idempotent)."""
    token = await refresh_tokens.get_by_hash(session, hash_refresh_token(raw_token))
    if token is not None:
        await refresh_tokens.revoke(session, token, now=datetime.now(UTC))
        await session.commit()


async def change_password(
    session: AsyncSession, *, user: User, old_password: str, new_password: str
) -> None:
    """Verify the old password, store the new Argon2 hash and revoke all refresh tokens.

    Raises:
        InvalidPasswordError: The old password does not match.
    """
    if not await run_in_threadpool(verify_password, old_password, user.password_hash):
        raise InvalidPasswordError()
    user.password_hash = await run_in_threadpool(hash_password, new_password)
    await refresh_tokens.revoke_all_for_user(session, user.id, now=datetime.now(UTC))
    await session.commit()
    logger.info("auth.password_changed", user_id=str(user.id))


async def get_user(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    """Active user by id (used by the auth dependency)."""
    return await users.get_by_id(session, user_id)


async def seed_admin(session: AsyncSession, settings: Settings) -> tuple[User, bool]:
    """Create the admin from `ADMIN_EMAIL`/`ADMIN_PASSWORD` if it does not exist.

    Returns:
        ``(user, created)``; ``created`` is ``False`` when the email already exists.
    """
    email = settings.ADMIN_EMAIL.strip().lower()
    existing = await users.get_by_email(session, email)
    if existing is not None:
        return existing, False
    password_hash = await run_in_threadpool(
        hash_password, settings.ADMIN_PASSWORD.get_secret_value()
    )
    user = await users.create(
        session,
        email=email,
        full_name="Administrator",
        password_hash=password_hash,
        role=UserRole.ADMIN,
    )
    await session.commit()
    logger.info("auth.admin_seeded", email=email)
    return user, True
