"""Database access for `users` (no commits here; services own transactions)."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import UserRole
from app.models.user import User


async def get_by_id(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    """User with ``user_id`` or ``None``."""
    return await session.get(User, user_id)


async def get_by_email(session: AsyncSession, email: str) -> User | None:
    """User with ``email`` (compared lowercased) or ``None``."""
    stmt = select(User).where(func.lower(User.email) == email.strip().lower())
    return (await session.execute(stmt)).scalar_one_or_none()


async def create(
    session: AsyncSession,
    *,
    email: str,
    full_name: str,
    password_hash: str,
    role: UserRole = UserRole.USER,
) -> User:
    """Insert a user (caller commits)."""
    user = User(
        email=email.strip().lower(),
        full_name=full_name.strip(),
        password_hash=password_hash,
        role=role,
    )
    session.add(user)
    await session.flush()
    return user
