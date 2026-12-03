"""Fixtures for integration tests: a migrated scratch database and a DB-backed API client."""

import asyncio
import uuid
from collections.abc import AsyncIterator, Iterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core import runtime
from app.core.ratelimit import limiter
from app.db.session import get_db
from app.main import app
from tests.integration import dbutils


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> None:
    """Keep per-test login attempts and runtime settings independent of earlier tests."""
    limiter.reset()
    runtime.reset()


@pytest.fixture(scope="session")
def migrated_database() -> Iterator[tuple[URL, str]]:
    """Create a scratch database, migrate it to head, drop it after the session."""
    url = dbutils.database_url()
    name = f"rag_tests_{uuid.uuid4().hex[:8]}"
    try:
        asyncio.run(dbutils.create_database(url, name))
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"PostgreSQL tidak tersedia: {exc}")
    upgrade = dbutils.run_alembic(url, name, "upgrade", "head")
    if upgrade.returncode != 0:  # pragma: no cover - migration failure
        asyncio.run(dbutils.drop_database(url, name))
        pytest.fail(f"alembic upgrade head gagal: {upgrade.stderr}")
    try:
        yield url, name
    finally:
        asyncio.run(dbutils.drop_database(url, name))


@pytest.fixture
async def db_session(migrated_database: tuple[URL, str]) -> AsyncIterator[AsyncSession]:
    """Session inside an outer transaction that is rolled back after each test."""
    url, name = migrated_database
    engine = create_async_engine(
        url.set(database=name).render_as_string(hide_password=False), poolclass=None
    )
    async with engine.connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()
    await engine.dispose()


@pytest.fixture
async def api_client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """HTTP client whose `get_db` dependency uses the rolled-back test session."""

    async def _override_db() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
    finally:
        app.dependency_overrides.clear()
