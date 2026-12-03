"""Database access for evaluation runs and results."""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat import Message
from app.models.enums import MessageRole, MessageStatus
from app.models.evaluation import EvaluationResult, EvaluationRun


async def get_run(session: AsyncSession, run_id: uuid.UUID) -> EvaluationRun | None:
    """Run by id."""
    return await session.get(EvaluationRun, run_id)


async def get_run_by_key(session: AsyncSession, run_key: str) -> EvaluationRun | None:
    """Run by its unique `run_key`."""
    return (
        await session.execute(select(EvaluationRun).where(EvaluationRun.run_key == run_key))
    ).scalar_one_or_none()


async def list_runs(
    session: AsyncSession,
    *,
    run_type: str | None = None,
    status: str | None = None,
    page: int = 1,
    size: int = 20,
) -> tuple[list[EvaluationRun], int]:
    """Page of runs, newest first, with optional filters."""
    stmt = select(EvaluationRun)
    if run_type is not None:
        stmt = stmt.where(EvaluationRun.run_type == run_type)
    if status is not None:
        stmt = stmt.where(EvaluationRun.status == status)
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = await session.execute(
        stmt.order_by(EvaluationRun.created_at.desc(), EvaluationRun.id)
        .offset((page - 1) * size)
        .limit(size)
    )
    return list(rows.scalars().all()), total


async def create_run(
    session: AsyncSession,
    *,
    run_type: str,
    run_key: str,
    methods: Sequence[str],
    config: dict[str, Any] | None = None,
    status: str = "pending",
    started_at: datetime | None = None,
) -> EvaluationRun:
    """Insert a run row."""
    run = EvaluationRun(
        run_type=run_type,
        run_key=run_key,
        methods=list(methods),
        config=config,
        summary=None,
        status=status,
        started_at=started_at,
    )
    session.add(run)
    await session.flush()
    return run


async def results_for_run(session: AsyncSession, run_id: uuid.UUID) -> list[EvaluationResult]:
    """Results of a run ordered by method then question id."""
    rows = await session.execute(
        select(EvaluationResult)
        .where(EvaluationResult.run_id == run_id)
        .order_by(EvaluationResult.method, EvaluationResult.question_id, EvaluationResult.id)
    )
    return list(rows.scalars().all())


async def replace_results(
    session: AsyncSession,
    run_id: uuid.UUID,
    results: Sequence[dict[str, Any]],
) -> int:
    """Delete the run's results and insert ``results`` (dicts with method/metrics/...)."""
    from sqlalchemy import delete

    await session.execute(delete(EvaluationResult).where(EvaluationResult.run_id == run_id))
    for item in results:
        session.add(
            EvaluationResult(
                run_id=run_id,
                method=str(item["method"]),
                question_id=item.get("question_id"),
                message_id=item.get("message_id"),
                metrics=dict(item.get("metrics") or {}),
            )
        )
    await session.flush()
    return len(results)


async def recent_answers(session: AsyncSession, *, limit: int) -> list[Message]:
    """Newest completed assistant answers with content, for online evaluation."""
    rows = await session.execute(
        select(Message)
        .where(
            Message.role == MessageRole.ASSISTANT,
            Message.status == MessageStatus.COMPLETE,
            Message.content != "",
        )
        .order_by(Message.created_at.desc(), Message.id)
        .limit(limit)
    )
    return list(rows.scalars().all())


async def question_before(session: AsyncSession, message: Message) -> Message | None:
    """Closest user question preceding an assistant answer in the same session."""
    return (
        await session.execute(
            select(Message)
            .where(
                Message.session_id == message.session_id,
                Message.role == MessageRole.USER,
                Message.created_at <= message.created_at,
            )
            .order_by(Message.created_at.desc(), Message.id)
            .limit(1)
        )
    ).scalar_one_or_none()
