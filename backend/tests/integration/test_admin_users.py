"""Admin user-management tests (docs/API_SPEC.md § 5)."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.enums import UserRole
from app.models.user import User
from app.repositories import users

PASSWORD = "rahasia123"
PASSWORD_HASH = hash_password(PASSWORD)
ADMIN_EMAIL = "admin@pens.ac.id"


async def make_user(
    session: AsyncSession,
    email: str,
    *,
    role: UserRole = UserRole.USER,
    is_active: bool = True,
) -> User:
    user = await users.create(
        session,
        email=email,
        full_name=email.split("@")[0],
        password_hash=PASSWORD_HASH,
        role=role,
    )
    user.is_active = is_active
    await session.commit()
    return user


async def login_headers(
    client: AsyncClient, email: str, password: str = PASSWORD
) -> dict[str, str]:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def make_admin(client: AsyncClient, session: AsyncSession) -> dict[str, str]:
    await make_user(session, ADMIN_EMAIL, role=UserRole.ADMIN)
    return await login_headers(client, ADMIN_EMAIL)


async def test_admin_routes_require_admin_role(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, "user@pens.ac.id")
    headers = await login_headers(api_client, "user@pens.ac.id")

    forbidden = await api_client.get("/api/v1/admin/users", headers=headers)
    anonymous = await api_client.get("/api/v1/admin/users")

    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"
    assert anonymous.status_code == 401


async def test_list_users_paginates_and_filters(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await make_admin(api_client, db_session)
    for i in range(25):
        await make_user(db_session, f"user{i:02d}@pens.ac.id")
    await make_user(db_session, "nonaktif1@pens.ac.id", is_active=False)
    await make_user(db_session, "nonaktif2@pens.ac.id", is_active=False)

    first = (await api_client.get("/api/v1/admin/users", headers=headers)).json()
    third = (await api_client.get("/api/v1/admin/users?page=3&size=10", headers=headers)).json()
    search = (await api_client.get("/api/v1/admin/users?q=user1", headers=headers)).json()
    admins = (await api_client.get("/api/v1/admin/users?role=admin", headers=headers)).json()
    inactive = (await api_client.get("/api/v1/admin/users?is_active=false", headers=headers)).json()

    assert first["total"] == 28
    assert first["page"] == 1 and first["size"] == 20
    assert len(first["items"]) == 20
    assert third["total"] == 28 and len(third["items"]) == 8
    assert search["total"] == 10
    assert admins["total"] == 1 and admins["items"][0]["email"] == ADMIN_EMAIL
    assert inactive["total"] == 2
    assert all(item["is_active"] is False for item in inactive["items"])


async def test_list_users_validates_pagination(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await make_admin(api_client, db_session)

    assert (await api_client.get("/api/v1/admin/users?page=0", headers=headers)).status_code == 422
    assert (
        await api_client.get("/api/v1/admin/users?size=101", headers=headers)
    ).status_code == 422


async def test_create_user_and_duplicate_email_conflict(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await make_admin(api_client, db_session)

    created = await api_client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "email": "Dosen@PENS.ac.id",
            "full_name": "Dosen Baru",
            "password": "passwordbaru",
            "role": "admin",
        },
    )
    duplicate = await api_client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "email": "dosen@pens.ac.id",
            "full_name": "Dosen Lain",
            "password": "passwordbaru",
        },
    )

    assert created.status_code == 201
    assert created.json()["email"] == "dosen@pens.ac.id"
    assert created.json()["role"] == "admin"
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "EMAIL_EXISTS"
    logged_in = await login_headers(api_client, "dosen@pens.ac.id", "passwordbaru")
    assert "Authorization" in logged_in


async def test_patch_updates_role_and_deactivation_revokes_refresh(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await make_admin(api_client, db_session)
    target = await make_user(db_session, "target@pens.ac.id")
    target_login = await api_client.post(
        "/api/v1/auth/login", json={"email": "target@pens.ac.id", "password": PASSWORD}
    )
    target_refresh = target_login.json()["refresh_token"]

    promoted = await api_client.patch(
        f"/api/v1/admin/users/{target.id}", headers=headers, json={"role": "admin"}
    )
    deactivated = await api_client.patch(
        f"/api/v1/admin/users/{target.id}", headers=headers, json={"is_active": False}
    )
    login_after = await api_client.post(
        "/api/v1/auth/login", json={"email": "target@pens.ac.id", "password": PASSWORD}
    )
    refresh_after = await api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": target_refresh}
    )

    assert promoted.status_code == 200
    assert promoted.json()["role"] == "admin"
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False
    assert login_after.status_code == 401
    assert refresh_after.status_code == 401


async def test_admin_cannot_demote_or_deactivate_self(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await make_admin(api_client, db_session)
    me = (await api_client.get("/api/v1/auth/me", headers=headers)).json()

    demote = await api_client.patch(
        f"/api/v1/admin/users/{me['id']}", headers=headers, json={"role": "user"}
    )
    deactivate = await api_client.patch(
        f"/api/v1/admin/users/{me['id']}", headers=headers, json={"is_active": False}
    )
    rename = await api_client.patch(
        f"/api/v1/admin/users/{me['id']}", headers=headers, json={"full_name": "Admin Utama"}
    )

    assert demote.status_code == 400
    assert demote.json()["error"]["code"] == "CANNOT_MODIFY_SELF"
    assert deactivate.status_code == 400
    assert rename.status_code == 200
    assert rename.json()["full_name"] == "Admin Utama"


async def test_update_requires_at_least_one_field(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await make_admin(api_client, db_session)
    target = await make_user(db_session, "target@pens.ac.id")

    response = await api_client.patch(f"/api/v1/admin/users/{target.id}", headers=headers, json={})

    assert response.status_code == 422


async def test_update_unknown_user_returns_404(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await make_admin(api_client, db_session)

    response = await api_client.patch(
        "/api/v1/admin/users/00000000-0000-0000-0000-000000000000",
        headers=headers,
        json={"full_name": "Tidak Ada"},
    )

    assert response.status_code == 404


async def test_reset_password_revokes_sessions(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await make_admin(api_client, db_session)
    target = await make_user(db_session, "target@pens.ac.id")
    tokens = (
        await api_client.post(
            "/api/v1/auth/login", json={"email": "target@pens.ac.id", "password": PASSWORD}
        )
    ).json()

    reset = await api_client.post(
        f"/api/v1/admin/users/{target.id}/reset-password",
        headers=headers,
        json={"new_password": "passwordbaru"},
    )
    old_login = await api_client.post(
        "/api/v1/auth/login", json={"email": "target@pens.ac.id", "password": PASSWORD}
    )
    new_login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": "target@pens.ac.id", "password": "passwordbaru"},
    )
    old_refresh = await api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )

    assert reset.status_code == 204
    assert old_login.status_code == 401
    assert new_login.status_code == 200
    assert old_refresh.status_code == 401


async def test_delete_user(api_client: AsyncClient, db_session: AsyncSession) -> None:
    headers = await make_admin(api_client, db_session)
    target = await make_user(db_session, "target@pens.ac.id")

    deleted = await api_client.delete(f"/api/v1/admin/users/{target.id}", headers=headers)
    again = await api_client.delete(f"/api/v1/admin/users/{target.id}", headers=headers)
    login_after = await api_client.post(
        "/api/v1/auth/login", json={"email": "target@pens.ac.id", "password": PASSWORD}
    )

    assert deleted.status_code == 204
    assert again.status_code == 404
    assert login_after.status_code == 401


async def test_admin_cannot_delete_self(api_client: AsyncClient, db_session: AsyncSession) -> None:
    headers = await make_admin(api_client, db_session)
    me = (await api_client.get("/api/v1/auth/me", headers=headers)).json()

    response = await api_client.delete(f"/api/v1/admin/users/{me['id']}", headers=headers)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "CANNOT_MODIFY_SELF"
