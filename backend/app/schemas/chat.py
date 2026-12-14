"""Chat schemas (docs/API_SPEC.md § 3)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class SessionCreate(BaseModel):
    """`POST /chat/sessions` body."""

    title: str | None = Field(default=None, max_length=255)


class SessionUpdate(BaseModel):
    """`PATCH /chat/sessions/{id}` body."""

    title: str = Field(min_length=1, max_length=255)


class SessionOut(BaseModel):
    """Session row."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str | None
    created_at: datetime
    updated_at: datetime


class FeedbackOut(BaseModel):
    """A rating on an assistant message."""

    model_config = ConfigDict(from_attributes=True)

    rating: int
    comment: str | None


class MessageOut(BaseModel):
    """One chat turn; `citations` mirrors the SSE payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    status: str
    rewritten_query: str | None
    citations: list[dict[str, Any]]
    chunking_method: str | None
    model: str | None
    latency_ms: dict[str, Any] | None
    created_at: datetime


class MessageDetail(MessageOut):
    """Message plus the caller's feedback (only for the session detail endpoint)."""

    feedback: FeedbackOut | None = None


class SessionDetail(SessionOut):
    """Session plus all its messages."""

    messages: list[MessageDetail] = Field(default_factory=list)


class MessageCreate(BaseModel):
    """`POST /chat/sessions/{id}/messages` body."""

    content: str = Field(min_length=1, max_length=4000)


class FeedbackRequest(BaseModel):
    """`POST /chat/messages/{id}/feedback` body."""

    rating: Literal[1, -1]
    comment: str | None = Field(default=None, max_length=1000)
