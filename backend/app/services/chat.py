"""Chat use cases: sessions, SSE answer streaming and feedback.

The stream persists the user message (and the assistant placeholder) before the response
starts, then writes the final assistant content when generation finishes. Both writes go
through separate sessions because FastAPI closes request-scoped dependencies before a
`StreamingResponse` body is sent.
"""

import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import ApiError, NotFoundError
from app.models.chat import ChatSession, Message
from app.models.enums import ChunkMethod, MessageRole, MessageStatus
from app.repositories import chat as repo
from rag.pipeline import RAGPipeline

logger = structlog.get_logger(__name__)

TITLE_CHARS = 60
"""Auto-title length: first 60 characters of the first question."""

HISTORY_LIMIT = 6
"""Messages fed to the query rewriter."""

type SessionMaker = async_sessionmaker[AsyncSession]
"""Factory of independent sessions (request-independent, used while streaming)."""


def sse(event: str, data: dict[str, Any]) -> str:
    """One Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def auto_title(content: str) -> str:
    """Session title from the first question."""
    collapsed = " ".join(content.split())
    return collapsed[:TITLE_CHARS]


async def get_owned_session(
    session: AsyncSession, session_id: uuid.UUID, user_id: uuid.UUID
) -> ChatSession:
    """Load a session of ``user_id`` or raise `NOT_FOUND`.

    Other users' sessions are reported as missing so their existence is not leaked.
    """
    chat_session = await repo.get_session(session, session_id)
    if chat_session is None or chat_session.user_id != user_id:
        raise NotFoundError("Sesi tidak ditemukan")
    return chat_session


async def list_sessions(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    page: int,
    size: int,
) -> tuple[list[ChatSession], int]:
    """Page of the user's sessions, newest activity first."""
    return await repo.list_sessions(session, user_id, page=page, size=size)


async def create_session(
    session: AsyncSession, *, user_id: uuid.UUID, title: str | None
) -> ChatSession:
    """Create an empty session (title may be filled from the first question later)."""
    chat_session = await repo.create_session(
        session, user_id=user_id, title=title.strip() if title else None
    )
    await session.commit()
    return chat_session


async def rename_session(
    session: AsyncSession, *, session_id: uuid.UUID, user_id: uuid.UUID, title: str
) -> ChatSession:
    """Set an explicit title."""
    chat_session = await get_owned_session(session, session_id, user_id)
    chat_session.title = title.strip()
    await session.commit()
    return chat_session


async def delete_session(
    session: AsyncSession, *, session_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    """Soft-delete a session."""
    chat_session = await get_owned_session(session, session_id, user_id)
    chat_session.deleted_at = chat_session.updated_at
    await session.commit()


async def session_messages(
    session: AsyncSession, session_id: uuid.UUID
) -> tuple[list[Message], dict[uuid.UUID, Any]]:
    """Messages of a session plus their feedback rows."""
    messages = await repo.messages(session, session_id)
    feedback = await repo.feedbacks(session, [message.id for message in messages])
    return messages, feedback


@dataclass(frozen=True)
class Turn:
    """A user question that has been persisted and is about to be streamed."""

    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    session_id: uuid.UUID
    question: str
    history: list[tuple[str, str]]


async def prepare_turn(
    session: AsyncSession,
    *,
    chat_session: ChatSession,
    user_id: uuid.UUID,
    content: str,
    method: ChunkMethod,
    model: str | None,
) -> Turn:
    """Persist the user message and the streaming assistant placeholder.

    The first question also sets the session title (60 characters).
    """
    history = await repo.history(session, chat_session.id, limit=HISTORY_LIMIT)
    if chat_session.title is None:
        chat_session.title = auto_title(content)
    user_message = await repo.create_message(
        session,
        session_id=chat_session.id,
        role=MessageRole.USER,
        content=content,
        chunking_method=method.value,
    )
    assistant = await repo.create_message(
        session,
        session_id=chat_session.id,
        role=MessageRole.ASSISTANT,
        content="",
        status=MessageStatus.STREAMING,
        chunking_method=method.value,
        model=model,
    )
    await repo.touch(session, chat_session)
    await session.commit()
    _ = user_id  # ownership was checked by the caller
    return Turn(
        user_message_id=user_message.id,
        assistant_message_id=assistant.id,
        session_id=chat_session.id,
        question=content,
        history=history,
    )


async def stream_turn(
    pipeline: RAGPipeline | None,
    sessions: SessionMaker,
    turn: Turn,
    *,
    failure: dict[str, str] | None = None,
) -> AsyncIterator[str]:
    """Yield SSE frames for ``turn`` and persist the assistant answer.

    Frames: ``start`` → ``token``* → ``citations`` → ``done``, or ``error`` instead of the
    last three when the pipeline could not be built or the model fails. An assistant row
    with `status=error` is stored with the partial text and the error under ``usage.error``.
    """
    yield sse(
        "start",
        {"message_id": str(turn.assistant_message_id), "session_id": str(turn.session_id)},
    )
    parts: list[str] = []
    citations: list[dict[str, Any]] = []
    contexts: list[dict[str, Any]] = []
    rewritten: str | None = None
    latency: dict[str, Any] = {}
    usage: dict[str, Any] = {}
    error: dict[str, str] | None = failure
    if error is None and pipeline is not None:
        try:
            async for event in pipeline.astream(
                turn.question, history=turn.history, rewrite=bool(turn.history)
            ):
                if event.event == "start":
                    contexts = list(event.data.get("contexts") or [])
                    rewritten = event.data.get("rewritten_query")
                elif event.event == "token":
                    delta = str(event.data.get("delta") or "")
                    if delta:
                        parts.append(delta)
                        yield sse("token", {"delta": delta})
                elif event.event == "citations":
                    citations = list(event.data.get("citations") or [])
                    yield sse("citations", {"citations": citations})
                elif event.event == "done":
                    latency = dict(event.data.get("latency_ms") or {})
                    usage = dict(event.data.get("usage") or {})
                elif event.event == "error":
                    error = {
                        "code": str(event.data.get("code") or "LLM_ERROR"),
                        "message": str(event.data.get("message") or "Terjadi kesalahan"),
                    }
        except Exception as exc:
            logger.warning("chat.stream_failed", error=repr(exc))
            error = {"code": "LLM_ERROR", "message": str(exc)}
    elif error is None:
        error = {"code": "LLM_UNAVAILABLE", "message": "Pipeline RAG tidak tersedia"}

    content = "".join(parts)
    if error is not None:
        usage = {**usage, "error": error}
    async with sessions() as session:
        message = await repo.get_message(session, turn.assistant_message_id)
        if message is not None:
            message.content = content
            message.status = MessageStatus.ERROR if error else MessageStatus.COMPLETE
            message.citations = citations
            message.rewritten_query = rewritten
            message.latency_ms = latency or None
            message.usage = usage or None
            await repo.replace_contexts(
                session,
                turn.assistant_message_id,
                [] if error else contexts,
            )
            chat_session = await repo.get_session(session, turn.session_id)
            if chat_session is not None:
                await repo.touch(session, chat_session)
            await session.commit()
        else:  # pragma: no cover - only if the row was deleted mid-stream
            await session.rollback()

    if error is not None:
        yield sse("error", error)
        return
    yield sse(
        "done",
        {"message_id": str(turn.assistant_message_id), "latency_ms": latency},
    )


async def set_feedback(
    session: AsyncSession,
    *,
    message_id: uuid.UUID,
    user_id: uuid.UUID,
    rating: int,
    comment: str | None,
) -> Any:
    """Rate an assistant message of the caller's own session (upsert)."""
    message = await repo.get_message(session, message_id)
    if message is None:
        raise NotFoundError("Pesan tidak ditemukan")
    chat_session = await repo.get_session(session, message.session_id)
    if chat_session is None or chat_session.user_id != user_id:
        raise NotFoundError("Pesan tidak ditemukan")
    if message.role is not MessageRole.ASSISTANT:
        raise ApiError(400, "INVALID_FEEDBACK_TARGET", "Feedback hanya untuk jawaban asisten")
    feedback = await repo.upsert_feedback(
        session, message_id=message_id, user_id=user_id, rating=rating, comment=comment
    )
    await session.commit()
    return feedback


__all__ = [
    "SessionMaker",
    "Turn",
    "auto_title",
    "create_session",
    "delete_session",
    "get_owned_session",
    "list_sessions",
    "prepare_turn",
    "rename_session",
    "session_messages",
    "set_feedback",
    "sse",
    "stream_turn",
]
