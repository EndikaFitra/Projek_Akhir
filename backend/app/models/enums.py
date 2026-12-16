"""Enum types stored as native PostgreSQL enums (docs/DATABASE_SCHEMA.md)."""

from enum import StrEnum


class UserRole(StrEnum):
    """`users.role`."""

    ADMIN = "admin"
    USER = "user"


class SourceType(StrEnum):
    """`documents.source_type`."""

    CORPUS_MD = "corpus_md"
    UPLOAD_PDF = "upload_pdf"
    UPLOAD_MD = "upload_md"


class DocumentStatus(StrEnum):
    """`documents.status` (ingestion lifecycle)."""

    UPLOADED = "uploaded"
    PARSING = "parsing"
    CHUNKING = "chunking"
    INDEXING = "indexing"
    READY = "ready"
    FAILED = "failed"


class ChunkMethod(StrEnum):
    """`documents.chunking_method` and `chunks.method`."""

    RECURSIVE = "recursive"
    HIERARCHICAL = "hierarchical"
    SEMANTIC = "semantic"


class MessageRole(StrEnum):
    """`messages.role`."""

    USER = "user"
    ASSISTANT = "assistant"


class MessageStatus(StrEnum):
    """`messages.status`."""

    COMPLETE = "complete"
    ERROR = "error"
    STREAMING = "streaming"


class RunType(StrEnum):
    """`evaluation_runs.run_type`."""

    OFFLINE = "offline"
    ONLINE = "online"
