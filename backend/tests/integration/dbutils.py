"""Helpers for throwaway PostgreSQL databases used by integration tests."""

import os
import subprocess
import sys
from pathlib import Path

import asyncpg
from sqlalchemy.engine import URL, make_url

from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[2]


def database_url() -> URL:
    """Configured PostgreSQL URL (`DATABASE_URL`)."""
    return make_url(get_settings().DATABASE_URL)


def connect_kwargs(url: URL, database: str) -> dict[str, object]:
    """asyncpg connection kwargs for ``database`` on the configured server."""
    return {
        "host": url.host,
        "port": url.port or 5432,
        "user": url.username,
        "password": url.password,
        "database": database,
    }


async def create_database(url: URL, name: str) -> None:
    """Create ``name`` (connects to the maintenance database)."""
    conn = await asyncpg.connect(**connect_kwargs(url, "postgres"), timeout=5)
    try:
        await conn.execute(f'CREATE DATABASE "{name}"')
    finally:
        await conn.close()


async def drop_database(url: URL, name: str) -> None:
    """Force-drop ``name`` and everything connected to it."""
    conn = await asyncpg.connect(**connect_kwargs(url, "postgres"), timeout=5)
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    finally:
        await conn.close()


async def snapshot(url: URL, name: str) -> tuple[list[str], list[str]]:
    """Public table and enum-type names currently in ``name``."""
    conn = await asyncpg.connect(**connect_kwargs(url, name), timeout=5)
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


def run_alembic(url: URL, name: str, *args: str) -> subprocess.CompletedProcess[str]:
    """Run ``python -m alembic`` against ``name`` with the URL passed via environment."""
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
