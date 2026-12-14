"""Background runner for online evaluations (own session, like ingestion jobs)."""

import uuid

from app.db.session import get_sessionmaker
from app.services import evaluations
from app.services.evaluations import OnlineEvaluator
from app.services.online_eval import build_online_evaluator


async def run_online_in_background(
    run_id: uuid.UUID, evaluator: OnlineEvaluator | None = None
) -> None:
    """Open a fresh session and run the online evaluation."""
    scorer = evaluator or build_online_evaluator()
    async with get_sessionmaker()() as session:
        await evaluations.run_online(session, run_id=run_id, evaluator=scorer)
