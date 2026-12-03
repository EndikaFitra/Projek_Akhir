"""Document ingestion tables (`documents`, `ingestion_jobs`, `chunks`)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ChunkMethod, DocumentStatus, SourceType
from app.models.mixins import TimestampMixin, enum_column

if TYPE_CHECKING:
    from app.models.user import User


class Document(TimestampMixin, Base):
    """A regulation document: corpus markdown or admin upload."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    doc_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(String(100))
    year: Mapped[int | None] = mapped_column(Integer)
    source_type: Mapped[SourceType] = mapped_column(
        enum_column(SourceType, "source_type"), nullable=False
    )
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    chunking_method: Mapped[ChunkMethod] = mapped_column(
        enum_column(ChunkMethod, "chunking_method"),
        default=ChunkMethod.HIERARCHICAL,
        server_default=ChunkMethod.HIERARCHICAL.value,
        nullable=False,
    )
    status: Mapped[DocumentStatus] = mapped_column(
        enum_column(DocumentStatus, "document_status"),
        default=DocumentStatus.UPLOADED,
        server_default=DocumentStatus.UPLOADED.value,
        nullable=False,
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    uploader: Mapped[User | None] = relationship(back_populates="documents")
    jobs: Mapped[list[IngestionJob]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )
    chunks: Mapped[list[Chunk]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )


class IngestionJob(TimestampMixin, Base):
    """Background ingestion progress for one document."""

    __tablename__ = "ingestion_jobs"
    __table_args__ = (CheckConstraint("progress >= 0 AND progress <= 100", name="progress_range"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending", nullable=False
    )
    stage: Mapped[str] = mapped_column(
        String(30), default="queued", server_default="queued", nullable=False
    )
    progress: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)
    log: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default="{}", nullable=False
    )

    document: Mapped[Document] = relationship(back_populates="jobs")


class Chunk(TimestampMixin, Base):
    """Lightweight mirror of a chunk for preview and citations (vectors live in Chroma)."""

    __tablename__ = "chunks"
    __table_args__ = (
        Index("ix_chunks_document_id_method_index", "document_id", "method", "index"),
        Index("ix_chunks_method", "method"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    method: Mapped[ChunkMethod] = mapped_column(
        enum_column(ChunkMethod, "chunking_method"), nullable=False
    )
    index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    n_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    heading_path: Mapped[str | None] = mapped_column(Text)
    bab: Mapped[str | None] = mapped_column(String(64))
    pasal: Mapped[str | None] = mapped_column(String(64))
    ayat: Mapped[str | None] = mapped_column(String(64))

    document: Mapped[Document] = relationship(back_populates="chunks")
