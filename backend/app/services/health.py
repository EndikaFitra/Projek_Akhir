"""Dependency checks backing `GET /api/v1/health`."""

import asyncio

import structlog
from sqlalchemy import text

from app.core.config import Settings
from app.db.chroma import get_chroma_client
from app.db.session import get_engine
from app.schemas.health import ComponentStatus, HealthResponse

logger = structlog.get_logger(__name__)

CHECK_TIMEOUT_SECONDS = 3.0


async def check_db(timeout_s: float = CHECK_TIMEOUT_SECONDS) -> ComponentStatus:
    """Run `SELECT 1` against PostgreSQL within `timeout_s` seconds."""
    try:
        async with asyncio.timeout(timeout_s), get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        logger.warning("health.db_failed", error=repr(exc))
        return "error"
    return "ok"


def _chroma_heartbeat() -> int:
    return get_chroma_client().heartbeat()


async def check_chroma(timeout_s: float = CHECK_TIMEOUT_SECONDS) -> ComponentStatus:
    """Call Chroma `heartbeat()` in a worker thread (sync client) within `timeout_s` seconds."""
    try:
        await asyncio.wait_for(asyncio.to_thread(_chroma_heartbeat), timeout=timeout_s)
    except Exception as exc:
        logger.warning("health.chroma_failed", error=repr(exc))
        return "error"
    return "ok"


def is_bm25_loaded(settings: Settings) -> bool:
    """Whether the BM25 index of the active chunking method exists on disk."""
    path = settings.ARTIFACTS_DIR / "bm25" / f"{settings.ACTIVE_CHUNKING_METHOD}.pkl"
    return path.is_file()


async def get_health(settings: Settings) -> HealthResponse:
    """Check DB and Chroma concurrently and aggregate the result."""
    db, chroma = await asyncio.gather(check_db(), check_chroma())
    return HealthResponse(
        status="ok" if db == "ok" and chroma == "ok" else "degraded",
        db=db,
        chroma=chroma,
        bm25_loaded=is_bm25_loaded(settings),
        active_method=settings.ACTIVE_CHUNKING_METHOD,
    )
