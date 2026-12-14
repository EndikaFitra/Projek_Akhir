"""Read-only queries for admin monitoring (stats and conversation logs)."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import Float, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat import ChatSession, Feedback, Message, MessageContext
from app.models.document import Chunk, Document
from app.models.enums import MessageRole
from app.models.user import User


@dataclass(frozen=True)
class ConversationRow:
    """One message with the owner's email and its rating (if any)."""

    message: Message
    user_email: str
    rating: int | None


def day_bounds(day: date) -> tuple[datetime, datetime]:
    """UTC ``[start, end)`` of one calendar day."""
    start = datetime.combine(day, time.min, tzinfo=UTC)
    return start, start + timedelta(days=1)


async def document_count(session: AsyncSession) -> int:
    """Active documents."""
    return int(
        await session.scalar(
            select(func.count()).select_from(Document).where(Document.is_active.is_(True))
        )
        or 0
    )


async def chunk_count(session: AsyncSession) -> int:
    """Chunks belonging to active documents (all methods)."""
    stmt = (
        select(func.count())
        .select_from(Chunk)
        .join(Document, Chunk.document_id == Document.id)
        .where(Document.is_active.is_(True))
    )
    return int(await session.scalar(stmt) or 0)


async def user_count(session: AsyncSession) -> int:
    """All user accounts (admins included)."""
    return int(await session.scalar(select(func.count()).select_from(User)) or 0)


async def question_count(
    session: AsyncSession, *, since: datetime, until: datetime | None = None
) -> int:
    """User messages created in ``[since, until)``."""
    stmt = (
        select(func.count())
        .select_from(Message)
        .where(Message.role == MessageRole.USER, Message.created_at >= since)
    )
    if until is not None:
        stmt = stmt.where(Message.created_at < until)
    return int(await session.scalar(stmt) or 0)


async def average_latency_ms(session: AsyncSession) -> float | None:
    """Mean of ``latency_ms.total`` over assistant messages that recorded it."""
    total_expr = Message.latency_ms["total"].astext
    value = await session.scalar(
        select(func.avg(cast(total_expr, Float))).where(
            Message.role == MessageRole.ASSISTANT, Message.latency_ms.is_not(None)
        )
    )
    return round(float(value), 1) if value is not None else None


async def feedback_counts(session: AsyncSession) -> tuple[int, int]:
    """``(positive, negative)`` feedback rows."""
    rows = await session.execute(select(Feedback.rating, func.count()).group_by(Feedback.rating))
    counts = {int(rating): int(count) for rating, count in rows}
    return counts.get(1, 0), counts.get(-1, 0)


async def questions_per_day(session: AsyncSession, *, days: int = 7) -> list[tuple[date, int]]:
    """User messages per UTC day, oldest first, zero-filled for the last ``days`` days."""
    today = datetime.now(UTC).date()
    since, _ = day_bounds(today - timedelta(days=days - 1))
    day = func.date_trunc("day", Message.created_at)
    rows = await session.execute(
        select(day, func.count())
        .where(Message.role == MessageRole.USER, Message.created_at >= since)
        .group_by(day)
    )
    observed = {row[0].date(): int(row[1]) for row in rows}
    return [
        (today - timedelta(days=offset), observed.get(today - timedelta(days=offset), 0))
        for offset in range(days - 1, -1, -1)
    ]


def _conversation_filters(
    *,
    user: str | None,
    date_from: date | None,
    date_to: date | None,
    rating: int | None,
) -> list[Any]:
    clauses: list[Any] = []
    if user:
        clauses.append(User.email.ilike(f"%{user}%"))
    if date_from is not None:
        clauses.append(Message.created_at >= day_bounds(date_from)[0])
    if date_to is not None:
        clauses.append(Message.created_at < day_bounds(date_to)[1])
    if rating is not None:
        clauses.append(Feedback.rating == rating)
    return clauses


async def list_conversations(
    session: AsyncSession,
    *,
    user: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    rating: int | None = None,
    page: int = 1,
    size: int = 20,
) -> tuple[list[ConversationRow], int]:
    """Page of messages (newest first) with owner email and rating."""
    stmt = (
        select(Message, User.email, Feedback.rating)
        .join(ChatSession, Message.session_id == ChatSession.id)
        .join(User, ChatSession.user_id == User.id)
        .outerjoin(Feedback, Feedback.message_id == Message.id)
        .where(
            *_conversation_filters(user=user, date_from=date_from, date_to=date_to, rating=rating)
        )
    )
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = await session.execute(
        stmt.order_by(Message.created_at.desc(), Message.id).offset((page - 1) * size).limit(size)
    )
    return [
        ConversationRow(message=message, user_email=email, rating=rating_value)
        for message, email, rating_value in rows
    ], total


async def get_conversation(session: AsyncSession, message_id: uuid.UUID) -> ConversationRow | None:
    """Message plus the owner's email and rating."""
    row = (
        await session.execute(
            select(Message, User.email, Feedback.rating)
            .join(ChatSession, Message.session_id == ChatSession.id)
            .join(User, ChatSession.user_id == User.id)
            .outerjoin(Feedback, Feedback.message_id == Message.id)
            .where(Message.id == message_id)
        )
    ).one_or_none()
    return (
        ConversationRow(message=row[0], user_email=row[1], rating=row[2])
        if row is not None
        else None
    )


async def neighbour_message(
    session: AsyncSession,
    *,
    session_id: uuid.UUID,
    anchor: Message,
    role: MessageRole,
    after: bool,
) -> Message | None:
    """Closest message with ``role`` before/after ``anchor`` in the same session."""
    order = Message.created_at.asc() if after else Message.created_at.desc()
    comparison = (
        Message.created_at > anchor.created_at if after else Message.created_at < anchor.created_at
    )
    return (
        await session.execute(
            select(Message)
            .where(
                Message.session_id == session_id,
                Message.role == role,
                comparison,
            )
            .order_by(order, Message.id)
            .limit(1)
        )
    ).scalar_one_or_none()


async def contexts(session: AsyncSession, message_id: uuid.UUID) -> Sequence[MessageContext]:
    """Retrieval log of a message, best rank first."""
    return list(
        (
            await session.execute(
                select(MessageContext)
                .where(MessageContext.message_id == message_id)
                .order_by(MessageContext.rank)
            )
        )
        .scalars()
        .all()
    )
