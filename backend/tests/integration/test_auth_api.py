"""Auth, RBAC and rate-limit tests against the migrated PostgreSQL database."""

from datetime import timedelta
from typing import Annotated, Any

import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_role
from app.core.config import Settings, get_settings
from app.core.errors import ApiError, api_error_handler
from app.core.ratelimit import limiter
from app.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.enums import UserRole
from app.models.user import User
from app.repositories import refresh_tokens, users
from app.services.auth import seed_admin

PASSWORD = "rahasia123"


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> None:
    limiter.reset()


async def make_user(
    session: AsyncSession,
    *,
    email: str = "mahasiswa@pens.ac.id",
    password: str = PASSWORD,
    role: UserRole = UserRole.USER,
    is_active: bool = True,
) -> User:
    user = await users.create(
        session,
        email=email,
        full_name="Mahasiswa PENS",
        password_hash=hash_password(password),
        role=role,
    )
    user.is_active = is_active
    await session.commit()
    return user


async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> Any:
    return await client.post("/api/v1/auth/login", json={"email": email, "password": password})


async def test_login_returns_tokens_and_profile(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session)

    response = await login(api_client, "Mahasiswa@PENS.ac.id")

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "mahasiswa@pens.ac.id"
    assert body["user"]["role"] == "user"
    assert body["user"]["last_login_at"] is not None
    assert create_access_token(user.id, get_settings())
    stored = await refresh_tokens.get_by_hash(db_session, hash_refresh_token(body["refresh_token"]))
    assert stored is not None
    assert stored.token_hash != body["refresh_token"]


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("mahasiswa@pens.ac.id", "salah"),
        ("tidak-ada@pens.ac.id", PASSWORD),
    ],
)
async def test_login_rejects_bad_credentials(
    api_client: AsyncClient, db_session: AsyncSession, email: str, password: str
) -> None:
    await make_user(db_session)

    response = await login(api_client, email, password)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_login_rejects_inactive_user(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, is_active=False)

    response = await login(api_client, "mahasiswa@pens.ac.id")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_me_requires_bearer_token(api_client: AsyncClient, db_session: AsyncSession) -> None:
    user = await make_user(db_session)
    token = create_access_token(user.id, get_settings())

    missing = await api_client.get("/api/v1/auth/me")
    garbage = await api_client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer bukan-token"}
    )
    ok = await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "UNAUTHORIZED"
    assert garbage.status_code == 401
    assert ok.status_code == 200
    assert ok.json()["id"] == str(user.id)


async def test_expired_access_token_is_rejected(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session)
    expired = create_access_token(user.id, get_settings(), expires_delta=timedelta(seconds=-5))

    response = await api_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}
    )

    assert response.status_code == 401


async def test_deactivated_user_token_is_rejected(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session)
    token = create_access_token(user.id, get_settings())
    user.is_active = False
    await db_session.commit()

    response = await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


async def test_refresh_rotation(api_client: AsyncClient, db_session: AsyncSession) -> None:
    await make_user(db_session)
    first = (await login(api_client, "mahasiswa@pens.ac.id")).json()

    rotated = await api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    second = rotated.json()

    assert rotated.status_code == 200
    assert second["refresh_token"] != first["refresh_token"]
    assert second["access_token"] != first["access_token"]

    reused = await api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"

    still_valid = await api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": second["refresh_token"]}
    )
    assert still_valid.status_code == 200


async def test_refresh_rejects_unknown_token(api_client: AsyncClient) -> None:
    response = await api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": "tidak-pernah-diterbitkan"}
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"


async def test_logout_revokes_refresh_token(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session)
    tokens = (await login(api_client, "mahasiswa@pens.ac.id")).json()

    gone = await api_client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    again = await api_client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    refreshed = await api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )

    assert gone.status_code == 204
    assert again.status_code == 204
    assert refreshed.status_code == 401


async def test_change_password(api_client: AsyncClient, db_session: AsyncSession) -> None:
    await make_user(db_session)
    tokens = (await login(api_client, "mahasiswa@pens.ac.id")).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    wrong = await api_client.patch(
        "/api/v1/auth/me/password",
        json={"old_password": "salah", "new_password": "barurahasia123"},
        headers=headers,
    )
    changed = await api_client.patch(
        "/api/v1/auth/me/password",
        json={"old_password": PASSWORD, "new_password": "barurahasia123"},
        headers=headers,
    )
    old_login = await login(api_client, "mahasiswa@pens.ac.id")
    new_login = await login(api_client, "mahasiswa@pens.ac.id", "barurahasia123")
    revoked_refresh = await api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )

    assert wrong.status_code == 400
    assert wrong.json()["error"]["code"] == "INVALID_PASSWORD"
    assert changed.status_code == 204
    assert old_login.status_code == 401
    assert new_login.status_code == 200
    assert revoked_refresh.status_code == 401


async def test_short_new_password_is_a_schema_error(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session)
    tokens = (await login(api_client, "mahasiswa@pens.ac.id")).json()

    response = await api_client.patch(
        "/api/v1/auth/me/password",
        json={"old_password": PASSWORD, "new_password": "pendek"},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )

    assert response.status_code == 422


async def test_login_rate_limit(api_client: AsyncClient, db_session: AsyncSession) -> None:
    await make_user(db_session)

    statuses = [
        (await login(api_client, "mahasiswa@pens.ac.id", "salah")).status_code for _ in range(5)
    ]
    blocked = await login(api_client, "mahasiswa@pens.ac.id", "salah")

    assert statuses == [401] * 5
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"


def admin_probe_app() -> FastAPI:
    """Minimal app exposing a route guarded by `require_role(UserRole.ADMIN)`."""
    probe = FastAPI()
    probe.add_exception_handler(ApiError, api_error_handler)

    @probe.get("/admin/probe")
    async def probe_route(
        user: Annotated[User, Depends(require_role(UserRole.ADMIN))],
    ) -> dict[str, str]:
        return {"email": user.email}

    return probe


async def test_role_guard_returns_403_for_regular_user(db_session: AsyncSession) -> None:
    admin = await make_user(db_session, email="admin@pens.ac.id", role=UserRole.ADMIN)
    regular = await make_user(db_session, email="user@pens.ac.id")
    probe = admin_probe_app()
    current: dict[str, User] = {"user": regular}

    async def override_user() -> User:
        return current["user"]

    probe.dependency_overrides[get_current_user] = override_user
    transport = ASGITransport(app=probe)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        forbidden = await client.get("/admin/probe")
        current["user"] = admin
        allowed = await client.get("/admin/probe")

    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"
    assert allowed.status_code == 200
    assert allowed.json() == {"email": "admin@pens.ac.id"}


async def test_seed_admin_is_idempotent(db_session: AsyncSession) -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        ADMIN_EMAIL="Admin@PENS.ac.id",
        ADMIN_PASSWORD=SecretStr("adminrahasia"),
    )

    first, created = await seed_admin(db_session, settings)
    second, created_again = await seed_admin(db_session, settings)

    assert created is True
    assert created_again is False
    assert first.id == second.id
    assert first.email == "admin@pens.ac.id"
    assert first.role is UserRole.ADMIN
    assert verify_password("adminrahasia", first.password_hash)
    by_email = await users.get_by_email(db_session, "admin@pens.ac.id")
    assert by_email is not None and by_email.id == first.id


async def test_refresh_token_for_deleted_user_is_rejected(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session)
    tokens = (await login(api_client, "mahasiswa@pens.ac.id")).json()
    await db_session.delete(user)
    await db_session.commit()

    response = await api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )

    assert response.status_code == 401
