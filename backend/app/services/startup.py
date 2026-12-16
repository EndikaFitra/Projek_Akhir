"""Best-effort startup tasks (admin seed)."""

import structlog

from app.core.config import Settings, get_settings
from app.db.session import get_sessionmaker
from app.services import auth as auth_service

logger = structlog.get_logger(__name__)


async def seed_admin_on_startup(settings: Settings | None = None) -> None:
    """Create the env-configured admin if missing; never prevents the app from starting."""
    cfg = settings or get_settings()
    try:
        async with get_sessionmaker()() as session:
            _, created = await auth_service.seed_admin(session, cfg)
    except Exception as exc:  # database may be down at boot; /health reports it
        logger.warning("startup.seed_admin_failed", error=repr(exc))
        return
    if created:
        logger.info("startup.admin_seeded", email=cfg.ADMIN_EMAIL)
