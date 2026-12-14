"""Admin user management endpoints (docs/API_SPEC.md § 5)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import CurrentUser, DbSession, require_role
from app.models.enums import UserRole
from app.schemas.admin_users import AdminPasswordReset, AdminUserCreate, AdminUserUpdate
from app.schemas.auth import UserOut
from app.schemas.common import Page
from app.services import admin_users as service

router = APIRouter(
    prefix="/admin/users",
    tags=["admin-users"],
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)

PageNumber = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


@router.get("", response_model=Page[UserOut])
async def list_users(
    session: DbSession,
    q: str | None = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
    page: PageNumber = 1,
    size: PageSize = 20,
) -> Page[UserOut]:
    """List users with optional search/filter and pagination."""
    items, total = await service.list_users(
        session, q=q, role=role, is_active=is_active, page=page, size=size
    )
    return Page[UserOut](
        items=[UserOut.model_validate(user) for user in items],
        total=total,
        page=page,
        size=size,
    )


@router.post("", response_model=UserOut, status_code=201)
async def create_user(body: AdminUserCreate, session: DbSession) -> UserOut:
    """Create a user (409 when the email already exists)."""
    user = await service.create_user(session, body)
    return UserOut.model_validate(user)


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: uuid.UUID,
    body: AdminUserUpdate,
    session: DbSession,
    actor: CurrentUser,
) -> UserOut:
    """Update profile/role/active flag; admins cannot demote or deactivate themselves."""
    user = await service.update_user(session, actor=actor, user_id=user_id, payload=body)
    return UserOut.model_validate(user)


@router.post("/{user_id}/reset-password", status_code=204)
async def reset_password(
    user_id: uuid.UUID, body: AdminPasswordReset, session: DbSession
) -> Response:
    """Set a new password and revoke the user's refresh tokens."""
    await service.reset_password(session, user_id=user_id, new_password=body.new_password)
    return Response(status_code=204)


@router.delete("/{user_id}", status_code=204)
async def delete_user(user_id: uuid.UUID, session: DbSession, actor: CurrentUser) -> Response:
    """Delete a user (admins cannot delete themselves)."""
    await service.delete_user(session, actor=actor, user_id=user_id)
    return Response(status_code=204)
