"""Migration test against a throwaway PostgreSQL database (skipped without PostgreSQL).

Creates `rag_migrations_test_<hex>`, runs `alembic upgrade head` and `alembic downgrade base`
in a subprocess, and drops the database afterwards. The surrounding schema is inspected with
asyncpg so the assertions cover what the migration actually emitted.
"""

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path

import asyncpg
import pytest
from sqlalchemy.engine import URL, make_url

from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[2]
EXPECTED_TABLES = {
    "users",
    "refresh_tokens",
    "documents",
    "ingestion_jobs",
    "chunks",
    "chat_sessions",
    "messages",
    "message_contexts",
    "feedback",
    "evaluation_runs",
    "evaluation_results",
}
EXPECTED_ENUMS = {
    "user_role",
    "source_type",
    "chunking_method",
    "document_status",
    "message_role",
    "message_status",
    "evaluation_run_type",
}


def _database_url() -> URL:
    return make_url(get_settings().DATABASE_URL)


def _connect_kwargs(url: URL, database: str) -> dict[str, object]:
    return {
        "host": url.host,
        "port": url.port or 5432,
        "user": url.username,
        "password": url.password,
        "database": database,
    }


async def _create_database(url: URL, name: str) -> None:
    conn = await asyncpg.connect(**_connect_kwargs(url, "postgres"), timeout=5)
    try:
        await conn.execute(f'CREATE DATABASE "{name}"')
    finally:
        await conn.close()


async def _drop_database(url: URL, name: str) -> None:
    conn = await asyncpg.connect(**_connect_kwargs(url, "postgres"), timeout=5)
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    finally:
        await conn.close()


async def _snapshot(url: URL, name: str) -> tuple[list[str], list[str]]:
    conn = await asyncpg.connect(**_connect_kwargs(url, name), timeout=5)
    try:
        tables = await conn.fetch(
            "select tablename from pg_tables where schemaname = 'public' order by 1"
        )
        enums = await conn.fetch(
            "select typname from pg_type "
            "where typtype = 'e' and typnamespace = 'public'::regnamespace"
        )
    finally:
        await conn.close()
    return [row["tablename"] for row in tables], [row["typname"] for row in enums]


def _alembic(url: URL, name: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "DATABASE_URL": url.set(database=name).render_as_string(hide_password=False),
    }
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )


@pytest.fixture
def scratch_database() -> Iterator[tuple[URL, str]]:
    url = _database_url()
    name = f"rag_migrations_test_{uuid.uuid4().hex[:8]}"
    try:
        asyncio.run(_create_database(url, name))
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"PostgreSQL tidak tersedia: {exc}")
    try:
        yield url, name
    finally:
        asyncio.run(_drop_database(url, name))


def test_upgrade_head_then_downgrade_base(scratch_database: tuple[URL, str]) -> None:
    url, name = scratch_database

    upgrade = _alembic(url, name, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stderr

    tables, enums = asyncio.run(_snapshot(url, name))
    assert set(tables) >= EXPECTED_TABLES
    assert set(enums) == EXPECTED_ENUMS

    downgrade = _alembic(url, name, "downgrade", "base")
    assert downgrade.returncode == 0, downgrade.stderr

    tables, enums = asyncio.run(_snapshot(url, name))
    assert set(tables) <= {"alembic_version"}
    assert EXPECTED_ENUMS.isdisjoint(enums)
