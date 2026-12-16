"""Tests for `GET /api/v1/health` with dependency checks stubbed out."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.main import app
from app.schemas.health import ComponentStatus
from app.services import health as health_service


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=None, ARTIFACTS_DIR=tmp_path, ACTIVE_CHUNKING_METHOD="hierarchical"
    )


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app.dependency_overrides[get_settings] = lambda: settings
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


def stub_checks(
    monkeypatch: pytest.MonkeyPatch, db: ComponentStatus, chroma: ComponentStatus
) -> None:
    async def fake_db(timeout_s: float = 0) -> ComponentStatus:
        return db

    async def fake_chroma(timeout_s: float = 0) -> ComponentStatus:
        return chroma

    monkeypatch.setattr(health_service, "check_db", fake_db)
    monkeypatch.setattr(health_service, "check_chroma", fake_chroma)


async def test_health_ok(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    stub_checks(monkeypatch, "ok", "ok")
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {
        "status": "ok",
        "db": "ok",
        "chroma": "ok",
        "bm25_loaded": False,
        "active_method": "hierarchical",
    }


@pytest.mark.parametrize(("db", "chroma"), [("error", "ok"), ("ok", "error"), ("error", "error")])
async def test_health_degraded_still_200(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    db: ComponentStatus,
    chroma: ComponentStatus,
) -> None:
    stub_checks(monkeypatch, db, chroma)
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "degraded"
    assert (body["db"], body["chroma"]) == (db, chroma)


async def test_health_bm25_loaded_when_pickle_exists(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    stub_checks(monkeypatch, "ok", "ok")
    bm25_dir = settings.ARTIFACTS_DIR / "bm25"
    bm25_dir.mkdir()
    (bm25_dir / "hierarchical.pkl").write_bytes(b"")
    resp = await client.get("/api/v1/health")
    assert resp.json()["bm25_loaded"] is True


async def test_check_chroma_returns_error_on_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom() -> int:
        raise ConnectionError("unreachable")

    monkeypatch.setattr(health_service, "_chroma_heartbeat", boom)
    assert await health_service.check_chroma(timeout_s=1) == "error"


async def test_check_chroma_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    import time

    def slow() -> int:
        time.sleep(0.5)
        return 1

    monkeypatch.setattr(health_service, "_chroma_heartbeat", slow)
    assert await health_service.check_chroma(timeout_s=0.05) == "error"
