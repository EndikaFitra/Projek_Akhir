"""Schema-level tests for the ORM models (no database required)."""

import uuid
from datetime import datetime

import app.models  # noqa: F401  (registers every table)
from app.db.base import Base
from app.models import (
    ChatSession,
    Chunk,
    ChunkMethod,
    Document,
    DocumentStatus,
    EvaluationResult,
    EvaluationRun,
    Feedback,
    IngestionJob,
    Message,
    MessageRole,
    MessageStatus,
    RefreshToken,
    RunType,
    SourceType,
    User,
    UserRole,
)

EXPECTED_TABLES = {
    "users",
    "refresh_tokens",
    "documents",
    "ingestion_jobs",
    "chunks",
    "chat_sessions",
    "messages",
    "message_contexts",
    "feedback",
    "evaluation_runs",
    "evaluation_results",
}


def test_every_schema_table_is_registered() -> None:
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_primary_keys_are_uuid_except_chunks() -> None:
    assert User.__table__.c.id.type.python_type is uuid.UUID
    assert RefreshToken.__table__.c.id.type.python_type is uuid.UUID
    assert Document.__table__.c.id.type.python_type is uuid.UUID
    assert ChatSession.__table__.c.id.type.python_type is uuid.UUID
    assert Message.__table__.c.id.type.python_type is uuid.UUID
    assert Chunk.__table__.c.id.type.python_type is str


def test_document_chunk_relationship_cascades_at_db_level() -> None:
    fk = next(iter(Chunk.__table__.c.document_id.foreign_keys))
    assert fk.target_fullname == "documents.id"
    assert fk.ondelete == "CASCADE"


def test_users_email_unique_and_chunking_method_enum() -> None:
    assert User.__table__.c.email.unique is True
    enums = Document.__table__.c.chunking_method.type.enums
    assert enums == [member.value for member in ChunkMethod]


def test_native_enum_values_match_strenum_members() -> None:
    cases = [
        (User.__table__.c.role, UserRole),
        (Document.__table__.c.source_type, SourceType),
        (Document.__table__.c.status, DocumentStatus),
        (Message.__table__.c.role, MessageRole),
        (Message.__table__.c.status, MessageStatus),
        (EvaluationRun.__table__.c.run_type, RunType),
    ]
    for column, enum_cls in cases:
        assert column.type.enums == [member.value for member in enum_cls]


def test_feedback_rating_is_guarded() -> None:
    checks = {c.name for c in Feedback.__table__.constraints if c.name}
    assert "ck_feedback_rating_values" in checks
    constraints = [c for c in IngestionJob.__table__.constraints if c.name]
    assert any("progress_range" in (c.name or "") for c in constraints)


def test_json_columns_have_server_defaults() -> None:
    for table, column in [
        (Message.__table__, "citations"),
        (IngestionJob.__table__, "log"),
        (EvaluationRun.__table__, "methods"),
        (EvaluationResult.__table__, "metrics"),
    ]:
        assert table.c[column].server_default is not None
        assert table.c[column].nullable is False


def test_timestamp_columns_are_timezone_aware() -> None:
    for table in Base.metadata.tables.values():
        assert table.c.created_at.type.timezone is True
        assert table.c.updated_at.type.timezone is True


def test_expected_indexes_exist() -> None:
    names = {index.name for table in Base.metadata.tables.values() for index in table.indexes}
    assert {
        "ix_chunks_document_id_method_index",
        "ix_chunks_method",
        "ix_chat_sessions_user_id_updated_at",
        "ix_message_contexts_message_id_rank",
        "ix_messages_session_id",
        "ix_refresh_tokens_user_id",
    } <= names


def test_utcnow_default_helper() -> None:
    from app.models.mixins import utcnow

    assert isinstance(utcnow(), datetime)
    assert utcnow().tzinfo is not None
