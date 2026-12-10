"""Database access for `users` (no commits here; services own transactions)."""

import uuid
from typing import Literal

from sqlalchemy import func, or_, select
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


async def list_users(
    session: AsyncSession,
    *,
    q: str | None = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
    page: int = 1,
    size: int = 20,
    order: Literal["asc", "desc"] = "desc",
) -> tuple[list[User], int]:
    """Filtered page of users and the total number of matches.

    Args:
        session: Database session.
        q: Case-insensitive substring match on email or full name.
        role: Filter by role.
        is_active: Filter by activation flag.
        page: 1-based page number.
        size: Page size.
        order: ``created_at`` ordering (newest first by default).
    """
    stmt = select(User)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.email.ilike(pattern), User.full_name.ilike(pattern)))
    if role is not None:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    created = User.created_at.asc() if order == "asc" else User.created_at.desc()
    stmt = stmt.order_by(created, User.email).offset((page - 1) * size).limit(size)
    items = list((await session.execute(stmt)).scalars().all())
    return items, total


async def delete(session: AsyncSession, user: User) -> None:
    """Delete ``user`` (caller commits)."""
    await session.delete(user)
    await session.flush()
