"""Chat endpoints: sessions, SSE answers and feedback (docs/API_SPEC.md § 3)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, DbSession, PipelineProviderDep, SessionFactory
from app.core.errors import ApiError
from app.core.ratelimit import bearer_key, limiter
from app.schemas.chat import (
    FeedbackOut,
    FeedbackRequest,
    MessageCreate,
    MessageDetail,
    MessageOut,
    SessionCreate,
    SessionDetail,
    SessionOut,
    SessionUpdate,
)
from app.schemas.common import Page
from app.services import chat as service
from app.services.rag_pipeline import active_method

router = APIRouter(prefix="/chat", tags=["chat"])

PageNumber = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


@router.get("/sessions", response_model=Page[SessionOut])
async def list_sessions(
    session: DbSession,
    user: CurrentUser,
    page: PageNumber = 1,
    size: PageSize = 20,
) -> Page[SessionOut]:
    """List the caller's sessions, most recently active first."""
    items, total = await service.list_sessions(session, user.id, page=page, size=size)
    return Page[SessionOut](
        items=[SessionOut.model_validate(chat_session) for chat_session in items],
        total=total,
        page=page,
        size=size,
    )


@router.post("/sessions", response_model=SessionOut, status_code=201)
async def create_session(body: SessionCreate, session: DbSession, user: CurrentUser) -> SessionOut:
    """Create an empty session (the first question may set the title)."""
    chat_session = await service.create_session(session, user_id=user.id, title=body.title)
    return SessionOut.model_validate(chat_session)


@router.get("/sessions/{session_id}", response_model=SessionDetail)
async def get_session(
    session_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> SessionDetail:
    """Session with every stored message (other users' sessions are 404)."""
    chat_session = await service.get_owned_session(session, session_id, user.id)
    messages, feedback = await service.session_messages(session, session_id)
    return SessionDetail(
        id=chat_session.id,
        title=chat_session.title,
        created_at=chat_session.created_at,
        updated_at=chat_session.updated_at,
        messages=[
            MessageDetail(
                **MessageOut.model_validate(message).model_dump(),
                feedback=(
                    FeedbackOut.model_validate(feedback[message.id])
                    if message.id in feedback
                    else None
                ),
            )
            for message in messages
        ],
    )


@router.patch("/sessions/{session_id}", response_model=SessionOut)
async def rename_session(
    session_id: uuid.UUID, body: SessionUpdate, session: DbSession, user: CurrentUser
) -> SessionOut:
    """Set an explicit session title."""
    chat_session = await service.rename_session(
        session, session_id=session_id, user_id=user.id, title=body.title
    )
    return SessionOut.model_validate(chat_session)


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(session_id: uuid.UUID, session: DbSession, user: CurrentUser) -> Response:
    """Soft-delete a session."""
    await service.delete_session(session, session_id=session_id, user_id=user.id)
    return Response(status_code=204)


@router.post("/sessions/{session_id}/messages")
@limiter.limit("20/minute", key_func=bearer_key)
async def post_message(
    request: Request,
    session_id: uuid.UUID,
    body: MessageCreate,
    session: DbSession,
    user: CurrentUser,
    provider: PipelineProviderDep,
    sessions: SessionFactory,
) -> StreamingResponse:
    """Persist the question, then stream the answer as Server-Sent Events."""
    chat_session = await service.get_owned_session(session, session_id, user.id)
    method = active_method()
    turn = await service.prepare_turn(
        session,
        chat_session=chat_session,
        user_id=user.id,
        content=body.content,
        method=method,
        model=provider.settings.LLM_MODEL,
    )
    pipeline = None
    failure: dict[str, str] | None = None
    try:
        pipeline = await provider.get(session, method)
    except ApiError as exc:
        failure = {"code": exc.code, "message": exc.message}
    return StreamingResponse(
        service.stream_turn(pipeline, sessions, turn, failure=failure),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/messages/{message_id}/feedback", response_model=FeedbackOut)
async def give_feedback(
    message_id: uuid.UUID,
    body: FeedbackRequest,
    session: DbSession,
    user: CurrentUser,
) -> FeedbackOut:
    """Rate an assistant answer of the caller's own session (one rating per message)."""
    feedback = await service.set_feedback(
        session,
        message_id=message_id,
        user_id=user.id,
        rating=body.rating,
        comment=body.comment,
    )
    return FeedbackOut.model_validate(feedback)
