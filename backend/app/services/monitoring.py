"""Admin monitoring: dashboard counters and conversation logs."""

import uuid
from datetime import UTC, date, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models.chat import Message
from app.models.enums import MessageRole
from app.repositories import monitoring as repo
from app.schemas.monitoring import (
    AdminStats,
    ConversationContext,
    ConversationDetail,
    ConversationMessage,
    DailyQuestions,
)


async def stats(session: AsyncSession) -> AdminStats:
    """Dashboard counters (active documents, UTC day windows)."""
    today = datetime.now(UTC).date()
    start, end = repo.day_bounds(today)
    positive, negative = await repo.feedback_counts(session)
    total_feedback = positive + negative
    return AdminStats(
        documents=await repo.document_count(session),
        chunks=await repo.chunk_count(session),
        users=await repo.user_count(session),
        questions_today=await repo.question_count(session, since=start, until=end),
        avg_latency_ms=await repo.average_latency_ms(session),
        positive_feedback_ratio=(round(positive / total_feedback, 3) if total_feedback else None),
        questions_per_day=[
            DailyQuestions(date=day, count=count)
            for day, count in await repo.questions_per_day(session)
        ],
    )


def conversation_message(row: repo.ConversationRow) -> ConversationMessage:
    """Flatten a `ConversationRow` into the API shape."""
    message = row.message
    return ConversationMessage(
        id=message.id,
        session_id=message.session_id,
        user_email=row.user_email,
        role=message.role.value,
        content=message.content,
        rewritten_query=message.rewritten_query,
        chunking_method=message.chunking_method,
        model=message.model,
        latency_ms=message.latency_ms,
        status=message.status.value,
        rating=row.rating,
        created_at=message.created_at,
    )


async def list_conversations(
    session: AsyncSession,
    *,
    user: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    rating: int | None = None,
    page: int = 1,
    size: int = 20,
) -> tuple[list[ConversationMessage], int]:
    """Page of logged messages (newest first)."""
    rows, total = await repo.list_conversations(
        session,
        user=user,
        date_from=date_from,
        date_to=date_to,
        rating=rating,
        page=page,
        size=size,
    )
    return [conversation_message(row) for row in rows], total


async def conversation_detail(session: AsyncSession, message_id: uuid.UUID) -> ConversationDetail:
    """Question, answer and retrieval log of one logged turn.

    For an assistant message the question is the preceding user message; for a user
    message the answer is the following assistant message. Contexts always come from the
    assistant message of the turn.
    """
    found = await repo.get_conversation(session, message_id)
    if found is None:
        raise NotFoundError("Pesan tidak ditemukan")
    message = found.message

    assistant: Message | None
    if message.role is MessageRole.ASSISTANT:
        assistant = message
        question = await repo.neighbour_message(
            session,
            session_id=message.session_id,
            anchor=message,
            role=MessageRole.USER,
            after=False,
        )
        question_text = question.content if question is not None else ""
    else:
        assistant = await repo.neighbour_message(
            session,
            session_id=message.session_id,
            anchor=message,
            role=MessageRole.ASSISTANT,
            after=True,
        )
        question_text = message.content

    contexts = await repo.contexts(session, assistant.id) if assistant is not None else []
    return ConversationDetail(
        message=conversation_message(found),
        question=question_text,
        answer=assistant.content if assistant is not None else None,
        contexts=[ConversationContext.model_validate(row) for row in contexts],
    )
