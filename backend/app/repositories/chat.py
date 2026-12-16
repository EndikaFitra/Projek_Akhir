"""Database access for chat sessions, messages, contexts and feedback (no commits here)."""

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat import ChatSession, Feedback, Message, MessageContext
from app.models.enums import MessageRole, MessageStatus
from app.models.mixins import utcnow


async def get_session(session: AsyncSession, session_id: uuid.UUID) -> ChatSession | None:
    """Active (not soft-deleted) session by id."""
    return (
        await session.execute(
            select(ChatSession).where(
                ChatSession.id == session_id, ChatSession.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()


async def list_sessions(
    session: AsyncSession, user_id: uuid.UUID, *, page: int = 1, size: int = 20
) -> tuple[list[ChatSession], int]:
    """Page of a user's active sessions plus the total, newest activity first."""
    stmt = select(ChatSession).where(
        ChatSession.user_id == user_id, ChatSession.deleted_at.is_(None)
    )
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    stmt = (
        stmt.order_by(ChatSession.updated_at.desc(), ChatSession.id)
        .offset((page - 1) * size)
        .limit(size)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def create_session(
    session: AsyncSession, *, user_id: uuid.UUID, title: str | None
) -> ChatSession:
    """Insert a new session row."""
    chat_session = ChatSession(user_id=user_id, title=title)
    session.add(chat_session)
    await session.flush()
    return chat_session


async def touch(session: AsyncSession, chat_session: ChatSession) -> None:
    """Bump `updated_at` (message activity) without changing the title."""
    chat_session.updated_at = utcnow()
    await session.flush()


async def messages(session: AsyncSession, session_id: uuid.UUID) -> list[Message]:
    """All messages of a session in creation order."""
    stmt = (
        select(Message)
        .where(Message.session_id == session_id)
        .order_by(Message.created_at, Message.id)
    )
    return list((await session.execute(stmt)).scalars().all())


async def history(
    session: AsyncSession, session_id: uuid.UUID, *, limit: int = 6
) -> list[tuple[str, str]]:
    """Most recent ``(role, content)`` pairs of a session, oldest first."""
    stmt = (
        select(Message)
        .where(
            Message.session_id == session_id,
            Message.status != MessageStatus.ERROR,
        )
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    return [(row.role.value, row.content) for row in reversed(rows)]


async def count_messages(session: AsyncSession, session_id: uuid.UUID) -> int:
    """Number of messages stored in a session."""
    return int(
        await session.scalar(
            select(func.count()).select_from(Message).where(Message.session_id == session_id)
        )
        or 0
    )


async def create_message(
    session: AsyncSession,
    *,
    session_id: uuid.UUID,
    role: MessageRole,
    content: str,
    status: MessageStatus = MessageStatus.COMPLETE,
    chunking_method: str | None = None,
    model: str | None = None,
    latency_ms: dict[str, Any] | None = None,
    usage: dict[str, Any] | None = None,
) -> Message:
    """Insert a message row."""
    now = utcnow()
    message = Message(
        session_id=session_id,
        role=role,
        content=content,
        status=status,
        chunking_method=chunking_method,
        model=model,
        latency_ms=latency_ms,
        usage=usage,
        created_at=now,
        updated_at=now,
    )
    session.add(message)
    await session.flush()
    return message


async def get_message(session: AsyncSession, message_id: uuid.UUID) -> Message | None:
    """Message by id."""
    return await session.get(Message, message_id)


async def replace_contexts(
    session: AsyncSession, message_id: uuid.UUID, contexts: Sequence[dict[str, Any]]
) -> int:
    """Store the retrieval log of an assistant message (rank 1 = best)."""
    await session.execute(delete(MessageContext).where(MessageContext.message_id == message_id))
    for position, context in enumerate(contexts, start=1):
        session.add(
            MessageContext(
                message_id=message_id,
                chunk_id=str(context.get("chunk_id") or ""),
                rank=position,
                dense_rank=context.get("dense_rank"),
                bm25_rank=context.get("bm25_rank"),
                rrf_score=float(context.get("rrf_score") or 0.0),
                text_snapshot=str(context.get("text") or ""),
            )
        )
    await session.flush()
    return len(contexts)


async def contexts(session: AsyncSession, message_id: uuid.UUID) -> list[MessageContext]:
    """Stored retrieval log of a message, best rank first."""
    stmt = (
        select(MessageContext)
        .where(MessageContext.message_id == message_id)
        .order_by(MessageContext.rank)
    )
    return list((await session.execute(stmt)).scalars().all())


async def feedbacks(
    session: AsyncSession, message_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, Feedback]:
    """Feedback rows keyed by message id (empty when there are none)."""
    if not message_ids:
        return {}
    stmt = select(Feedback).where(Feedback.message_id.in_(list(message_ids)))
    return {row.message_id: row for row in (await session.execute(stmt)).scalars().all()}


async def get_feedback(session: AsyncSession, message_id: uuid.UUID) -> Feedback | None:
    """Feedback attached to a message, if any."""
    return (
        await session.execute(select(Feedback).where(Feedback.message_id == message_id))
    ).scalar_one_or_none()


async def upsert_feedback(
    session: AsyncSession,
    *,
    message_id: uuid.UUID,
    user_id: uuid.UUID,
    rating: int,
    comment: str | None,
) -> Feedback:
    """Create or replace the single feedback row of a message."""
    feedback = await get_feedback(session, message_id)
    if feedback is None:
        feedback = Feedback(message_id=message_id, user_id=user_id, rating=rating, comment=comment)
        session.add(feedback)
    else:
        feedback.user_id = user_id
        feedback.rating = rating
        feedback.comment = comment
    await session.flush()
    return feedback
