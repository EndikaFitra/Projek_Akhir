"""Admin monitoring schemas (docs/API_SPEC.md § 6)."""

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ChunkMethod


class DailyQuestions(BaseModel):
    """One point of the `questions_per_day` series."""

    date: date
    count: int


class AdminStats(BaseModel):
    """Dashboard counters (documents/chunks count active documents only)."""

    documents: int
    chunks: int
    users: int
    questions_today: int
    avg_latency_ms: float | None
    positive_feedback_ratio: float | None
    questions_per_day: list[DailyQuestions]


class ConversationMessage(BaseModel):
    """One logged message with its owner and rating."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    user_email: str
    role: str
    content: str
    rewritten_query: str | None
    chunking_method: str | None
    model: str | None
    latency_ms: dict[str, Any] | None
    status: str
    rating: int | None
    created_at: datetime


class ConversationContext(BaseModel):
    """Stored retrieval log entry of an assistant answer."""

    model_config = ConfigDict(from_attributes=True)

    rank: int
    chunk_id: str
    dense_rank: int | None
    bm25_rank: int | None
    rrf_score: float
    text_snapshot: str


class ConversationDetail(BaseModel):
    """Question, answer and retrieved contexts of one logged turn."""

    message: ConversationMessage
    question: str
    answer: str | None
    contexts: list[ConversationContext]


class ChunkingSettings(BaseModel):
    """`/admin/settings` payload."""

    active_chunking_method: ChunkMethod
    available_methods: list[ChunkMethod] = Field(
        description="Metode yang memiliki chunk pada dokumen aktif"
    )


class ChunkingSettingsUpdate(BaseModel):
    """`PATCH /admin/settings` body."""

    active_chunking_method: ChunkMethod = Field(
        description="Metode chunking yang dipakai chatbot (recursive/hierarchical/semantic)"
    )
