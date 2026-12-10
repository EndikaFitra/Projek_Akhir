"""Migration test against a throwaway PostgreSQL database (skipped without PostgreSQL).

Creates `rag_migrations_test_<hex>`, runs `alembic upgrade head` and `alembic downgrade base`
in a subprocess, and drops the database afterwards. The surrounding schema is inspected with
asyncpg so the assertions cover what the migration actually emitted.
"""

import asyncio
import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy.engine import URL

from tests.integration import dbutils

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


@pytest.fixture
def scratch_database() -> Iterator[tuple[URL, str]]:
    url = dbutils.database_url()
    name = f"rag_migrations_test_{uuid.uuid4().hex[:8]}"
    try:
        asyncio.run(dbutils.create_database(url, name))
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"PostgreSQL tidak tersedia: {exc}")
    try:
        yield url, name
    finally:
        asyncio.run(dbutils.drop_database(url, name))


def test_upgrade_head_then_downgrade_base(scratch_database: tuple[URL, str]) -> None:
    url, name = scratch_database

    upgrade = dbutils.run_alembic(url, name, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stderr

    tables, enums = asyncio.run(dbutils.snapshot(url, name))
    assert set(tables) >= EXPECTED_TABLES
    assert set(enums) == EXPECTED_ENUMS

    downgrade = dbutils.run_alembic(url, name, "downgrade", "base")
    assert downgrade.returncode == 0, downgrade.stderr

    tables, enums = asyncio.run(dbutils.snapshot(url, name))
    assert set(tables) <= {"alembic_version"}
    assert EXPECTED_ENUMS.isdisjoint(enums)
