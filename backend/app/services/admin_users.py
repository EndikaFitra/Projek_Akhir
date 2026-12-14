"""Admin user management (docs/API_SPEC.md § 5)."""

import uuid
from datetime import UTC, datetime

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.errors import ApiError, ConflictError, NotFoundError
from app.core.security import hash_password
from app.models.enums import UserRole
from app.models.user import User
from app.repositories import refresh_tokens, users
from app.schemas.admin_users import AdminUserCreate, AdminUserUpdate

logger = structlog.get_logger(__name__)


async def list_users(
    session: AsyncSession,
    *,
    q: str | None,
    role: UserRole | None,
    is_active: bool | None,
    page: int,
    size: int,
) -> tuple[list[User], int]:
    """Filtered, paginated users (see `users.list_users`)."""
    return await users.list_users(
        session, q=q, role=role, is_active=is_active, page=page, size=size
    )


async def get_user_or_404(session: AsyncSession, user_id: uuid.UUID) -> User:
    """Load a user or raise `NOT_FOUND`."""
    user = await users.get_by_id(session, user_id)
    if user is None:
        raise NotFoundError("Pengguna tidak ditemukan")
    return user


async def create_user(session: AsyncSession, payload: AdminUserCreate) -> User:
    """Create a user with an Argon2 hash.

    Raises:
        ConflictError: The email already exists (409 ``EMAIL_EXISTS``).
    """
    if await users.get_by_email(session, payload.email) is not None:
        raise ConflictError("EMAIL_EXISTS", "Email sudah terdaftar")
    password_hash = await run_in_threadpool(hash_password, payload.password)
    try:
        user = await users.create(
            session,
            email=payload.email,
            full_name=payload.full_name,
            password_hash=password_hash,
            role=payload.role,
        )
    except IntegrityError as exc:  # unique constraint race
        await session.rollback()
        raise ConflictError("EMAIL_EXISTS", "Email sudah terdaftar") from exc
    await session.commit()
    logger.info("admin.user_created", user_id=str(user.id), role=user.role.value)
    return user


async def update_user(
    session: AsyncSession, *, actor: User, user_id: uuid.UUID, payload: AdminUserUpdate
) -> User:
    """Patch a user; an admin may not demote or deactivate themselves (400).

    Deactivating a user revokes their refresh tokens.
    """
    user = await get_user_or_404(session, user_id)
    if user.id == actor.id:
        if payload.role is not None and payload.role is not user.role:
            raise ApiError(400, "CANNOT_MODIFY_SELF", "Admin tidak dapat mengubah role dirinya")
        if payload.is_active is False:
            raise ApiError(
                400, "CANNOT_MODIFY_SELF", "Admin tidak dapat menonaktifkan dirinya sendiri"
            )
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
        if payload.is_active is False:
            await refresh_tokens.revoke_all_for_user(session, user.id, now=datetime.now(UTC))
    await session.commit()
    logger.info("admin.user_updated", user_id=str(user.id), actor_id=str(actor.id))
    return user


async def reset_password(session: AsyncSession, *, user_id: uuid.UUID, new_password: str) -> User:
    """Store a new Argon2 hash and revoke every refresh token of the user."""
    user = await get_user_or_404(session, user_id)
    user.password_hash = await run_in_threadpool(hash_password, new_password)
    await refresh_tokens.revoke_all_for_user(session, user.id, now=datetime.now(UTC))
    await session.commit()
    logger.info("admin.password_reset", user_id=str(user.id))
    return user


async def delete_user(session: AsyncSession, *, actor: User, user_id: uuid.UUID) -> None:
    """Delete a user; an admin may not delete themselves (400)."""
    user = await get_user_or_404(session, user_id)
    if user.id == actor.id:
        raise ApiError(400, "CANNOT_MODIFY_SELF", "Admin tidak dapat menghapus dirinya sendiri")
    await users.delete(session, user)
    await session.commit()
    logger.info("admin.user_deleted", user_id=str(user.id), actor_id=str(actor.id))
