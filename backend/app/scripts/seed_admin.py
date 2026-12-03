"""Create the admin account from `ADMIN_EMAIL` / `ADMIN_PASSWORD`.

Run with::

    uv run python -m app.scripts.seed_admin

Idempotent: prints whether the account was created or already existed.
"""

import asyncio

from app.core.config import get_settings
from app.db.session import get_engine, get_sessionmaker
from app.services.auth import seed_admin


async def main() -> int:
    """Seed the admin user and dispose the engine."""
    settings = get_settings()
    async with get_sessionmaker()() as session:
        user, created = await seed_admin(session, settings)
    status = "created" if created else "already exists"
    print(f"admin {user.email}: {status}")
    await get_engine().dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
