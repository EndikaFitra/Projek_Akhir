"""Background runners for ingestion jobs."""

import uuid

import structlog

from app.db.session import get_sessionmaker
from app.services.ingestion import IngestionDeps, default_deps, run_job

logger = structlog.get_logger(__name__)


async def run_job_in_background(job_id: uuid.UUID) -> None:
    """Open a dedicated session and execute ``job_id``.

    ``run_job`` records failures on the job/document rows, so this only guards against an
    unusable database or a missing Chroma server at schedule time.
    """
    try:
        deps: IngestionDeps = default_deps()
        async with get_sessionmaker()() as session:
            await run_job(session, job_id=job_id, deps=deps)
    except Exception as exc:  # pragma: no cover - environment dependent
        logger.error("ingestion.background_failed", job_id=str(job_id), error=repr(exc))
