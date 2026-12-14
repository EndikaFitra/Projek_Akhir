"""Admin monitoring endpoints: stats, conversation log and active-method settings."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import AppSettings, DbSession, require_role
from app.core import runtime
from app.core.errors import ApiError, ConflictError
from app.models.enums import UserRole
from app.schemas.common import Page
from app.schemas.monitoring import (
    AdminStats,
    ChunkingSettings,
    ChunkingSettingsUpdate,
    ConversationDetail,
    ConversationMessage,
)
from app.services import monitoring
from app.services.rag_pipeline import active_method, indexed_methods

router = APIRouter(
    prefix="/admin",
    tags=["admin-monitoring"],
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)

PageNumber = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


@router.get("/stats", response_model=AdminStats)
async def get_stats(session: DbSession) -> AdminStats:
    """Dashboard counters computed from documents, messages and feedback."""
    return await monitoring.stats(session)


@router.get("/conversations", response_model=Page[ConversationMessage])
async def list_conversations(
    session: DbSession,
    user: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    rating: int | None = Query(default=None, ge=-1, le=1),
    page: PageNumber = 1,
    size: PageSize = 20,
) -> Page[ConversationMessage]:
    """Logged messages, newest first; filter by user email, UTC date and rating."""
    if rating == 0:
        raise ApiError(422, "INVALID_FILTER", "rating harus 1 atau -1")
    items, total = await monitoring.list_conversations(
        session,
        user=user,
        date_from=date_from,
        date_to=date_to,
        rating=rating,
        page=page,
        size=size,
    )
    return Page[ConversationMessage](items=items, total=total, page=page, size=size)


@router.get("/conversations/{message_id}", response_model=ConversationDetail)
async def get_conversation(message_id: uuid.UUID, session: DbSession) -> ConversationDetail:
    """Question, answer and stored retrieval log of one logged turn."""
    return await monitoring.conversation_detail(session, message_id)


@router.get("/settings", response_model=ChunkingSettings)
async def get_chunking_settings(settings: AppSettings, session: DbSession) -> ChunkingSettings:
    """Active chunking method (admin override, else `ACTIVE_CHUNKING_METHOD`)."""
    return ChunkingSettings(
        active_chunking_method=active_method(settings),
        available_methods=await indexed_methods(session),
    )


@router.patch("/settings", response_model=ChunkingSettings)
async def update_chunking_settings(
    body: ChunkingSettingsUpdate, settings: AppSettings, session: DbSession
) -> ChunkingSettings:
    """Switch the method used by the chatbot (process-local, resets on restart)."""
    available = await indexed_methods(session)
    method = body.active_chunking_method
    if method not in available:
        raise ConflictError(
            "METHOD_NOT_INDEXED",
            f"Metode {method.value} belum diindeks untuk dokumen aktif. "
            "Impor korpus untuk metode ini sebelum mengaktifkannya.",
            {"method": method.value, "available_methods": [item.value for item in available]},
        )
    runtime.set_active_method(method)
    return ChunkingSettings(active_chunking_method=method, available_methods=available)
