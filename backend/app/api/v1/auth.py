"""Authentication endpoints (docs/API_SPEC.md § 2)."""

from fastapi import APIRouter, Request, Response

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.core.ratelimit import limiter
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    PasswordChangeRequest,
    RefreshRequest,
    TokenResponse,
    UserOut,
)
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _token_response(user: User, pair: auth_service.TokenPair) -> TokenResponse:
    return TokenResponse(
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        user=UserOut.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse)
@limiter.limit("5/minute")
async def login(
    request: Request,
    body: LoginRequest,
    session: DbSession,
    settings: AppSettings,
) -> TokenResponse:
    """Verify credentials and return an access/refresh pair (5 attempts per minute)."""
    user, pair = await auth_service.login(
        session, email=body.email, password=body.password, settings=settings
    )
    return _token_response(user, pair)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    body: RefreshRequest,
    session: DbSession,
    settings: AppSettings,
) -> TokenResponse:
    """Rotate the refresh token (the old one is revoked immediately)."""
    user, pair = await auth_service.refresh(
        session, raw_token=body.refresh_token, settings=settings
    )
    return _token_response(user, pair)


@router.post("/logout", status_code=204)
async def logout(
    body: RefreshRequest,
    session: DbSession,
    _: CurrentUser,
) -> Response:
    """Revoke the given refresh token (idempotent)."""
    await auth_service.logout(session, raw_token=body.refresh_token)
    return Response(status_code=204)


@router.get("/me", response_model=UserOut)
async def me(current_user: CurrentUser) -> UserOut:
    """Profile of the authenticated user."""
    return UserOut.model_validate(current_user)


@router.patch("/me/password", status_code=204)
async def change_password(
    body: PasswordChangeRequest,
    session: DbSession,
    current_user: CurrentUser,
) -> Response:
    """Change the password and revoke every existing refresh token."""
    await auth_service.change_password(
        session,
        user=current_user,
        old_password=body.old_password,
        new_password=body.new_password,
    )
    return Response(status_code=204)
