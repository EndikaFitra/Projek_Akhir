"""Database access for `refresh_tokens` (hashed tokens, rotation, revocation)."""

import uuid
from datetime import datetime
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import RefreshToken


async def create(
    session: AsyncSession, *, user_id: uuid.UUID, token_hash: str, expires_at: datetime
) -> RefreshToken:
    """Insert a refresh token row (caller commits)."""
    token = RefreshToken(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
    session.add(token)
    await session.flush()
    return token


async def get_by_hash(session: AsyncSession, token_hash: str) -> RefreshToken | None:
    """Refresh token row for a hash or ``None``."""
    stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    return (await session.execute(stmt)).scalar_one_or_none()


async def revoke(session: AsyncSession, token: RefreshToken, *, now: datetime) -> None:
    """Mark ``token`` revoked (idempotent for an already-revoked row)."""
    if token.revoked_at is None:
        token.revoked_at = now
        await session.flush()


async def revoke_all_for_user(session: AsyncSession, user_id: uuid.UUID, *, now: datetime) -> int:
    """Revoke every still-active token of ``user_id``; returns the number revoked."""
    stmt = (
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    result = await session.execute(stmt)
    await session.flush()
    return int(cast(CursorResult[Any], result).rowcount or 0)
