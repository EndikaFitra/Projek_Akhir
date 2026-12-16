"""Admin document-management schemas (docs/API_SPEC.md § 4)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import ChunkingMethod
from app.models.enums import DocumentStatus, SourceType


class IngestionJobOut(BaseModel):
    """`GET /admin/jobs/{job_id}` payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    status: str
    stage: str
    progress: int
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class DocumentOut(BaseModel):
    """Document row as returned by the admin endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    doc_key: str
    title: str
    category: str | None
    year: int | None
    source_type: SourceType
    source_url: str | None
    sha256: str
    chunking_method: str
    status: DocumentStatus
    error_message: str | None
    is_active: bool
    chunk_count: int
    uploaded_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class DocumentDetail(DocumentOut):
    """Document plus its most recent ingestion job."""

    last_job: IngestionJobOut | None = None


class DocumentAccepted(BaseModel):
    """`202` response of upload / replace / reindex: the document and the queued job."""

    document: DocumentOut
    job_id: uuid.UUID


class DocumentUpdate(BaseModel):
    """`PATCH /admin/documents/{id}` body (at least one field required)."""

    title: str | None = Field(default=None, min_length=1, max_length=500)
    category: str | None = Field(default=None, max_length=100)
    year: int | None = Field(default=None, ge=1900, le=2100)
    is_active: bool | None = None


class ReindexRequest(BaseModel):
    """`POST /admin/documents/{id}/reindex` body."""

    chunking_method: ChunkingMethod | None = None


class ChunkOut(BaseModel):
    """Chunk preview row (vectors live in Chroma)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: uuid.UUID
    method: str
    index: int
    text: str
    n_tokens: int
    heading_path: str | None
    bab: str | None
    pasal: str | None
    ayat: str | None
