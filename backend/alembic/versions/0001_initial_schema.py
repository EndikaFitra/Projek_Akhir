"""Initial schema: users, documents, chunks, chat, feedback and evaluation tables.

Revision ID: 0001
Revises:
Create Date: 2026-12-03

Hand-written to match `app/models` exactly (docs/DATABASE_SCHEMA.md). PostgreSQL enum
types are created once up front and dropped last on downgrade; columns reference them with
``create_type=False`` so each type is created exactly once.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

USER_ROLE = postgresql.ENUM("admin", "user", name="user_role", create_type=False)
SOURCE_TYPE = postgresql.ENUM(
    "corpus_md", "upload_pdf", "upload_md", name="source_type", create_type=False
)
CHUNKING_METHOD = postgresql.ENUM(
    "recursive", "hierarchical", "semantic", name="chunking_method", create_type=False
)
DOCUMENT_STATUS = postgresql.ENUM(
    "uploaded",
    "parsing",
    "chunking",
    "indexing",
    "ready",
    "failed",
    name="document_status",
    create_type=False,
)
MESSAGE_ROLE = postgresql.ENUM("user", "assistant", name="message_role", create_type=False)
MESSAGE_STATUS = postgresql.ENUM(
    "complete", "error", "streaming", name="message_status", create_type=False
)
EVALUATION_RUN_TYPE = postgresql.ENUM(
    "offline", "online", name="evaluation_run_type", create_type=False
)

ENUMS: tuple[postgresql.ENUM, ...] = (
    USER_ROLE,
    SOURCE_TYPE,
    CHUNKING_METHOD,
    DOCUMENT_STATUS,
    MESSAGE_ROLE,
    MESSAGE_STATUS,
    EVALUATION_RUN_TYPE,
)

TIMESTAMPS = (
    sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    ),
    sa.Column(
        "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    ),
)


def upgrade() -> None:
    bind = op.get_bind()
    for enum in ENUMS:
        enum.create(bind, checkfirst=True)

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", USER_ROLE, server_default="user", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True)),
        *TIMESTAMPS,
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    op.create_table(
        "refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_refresh_tokens_user_id_users"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        *TIMESTAMPS,
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])

    op.create_table(
        "documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("doc_key", sa.String(255), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("category", sa.String(100)),
        sa.Column("year", sa.Integer()),
        sa.Column("source_type", SOURCE_TYPE, nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text()),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column(
            "chunking_method", CHUNKING_METHOD, server_default="hierarchical", nullable=False
        ),
        sa.Column("status", DOCUMENT_STATUS, server_default="uploaded", nullable=False),
        sa.Column("error_message", sa.Text()),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("chunk_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "uploaded_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL", name="fk_documents_uploaded_by_users"),
        ),
        *TIMESTAMPS,
        sa.UniqueConstraint("doc_key", name="uq_documents_doc_key"),
    )
    op.create_index("ix_documents_sha256", "documents", ["sha256"])

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "documents.id", ondelete="CASCADE", name="fk_ingestion_jobs_document_id_documents"
            ),
            nullable=False,
        ),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("stage", sa.String(30), server_default="queued", nullable=False),
        sa.Column("progress", sa.Integer(), server_default="0", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("error_message", sa.Text()),
        sa.Column("log", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        *TIMESTAMPS,
        sa.CheckConstraint(
            "progress >= 0 AND progress <= 100", name="ck_ingestion_jobs_progress_range"
        ),
    )
    op.create_index("ix_ingestion_jobs_document_id", "ingestion_jobs", ["document_id"])

    op.create_table(
        "chunks",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "documents.id", ondelete="CASCADE", name="fk_chunks_document_id_documents"
            ),
            nullable=False,
        ),
        sa.Column("method", CHUNKING_METHOD, nullable=False),
        sa.Column("index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("n_tokens", sa.Integer(), nullable=False),
        sa.Column("heading_path", sa.Text()),
        sa.Column("bab", sa.String(64)),
        sa.Column("pasal", sa.String(64)),
        sa.Column("ayat", sa.String(64)),
        *TIMESTAMPS,
    )
    op.create_index(
        "ix_chunks_document_id_method_index", "chunks", ["document_id", "method", "index"]
    )
    op.create_index("ix_chunks_method", "chunks", ["method"])

    op.create_table(
        "chat_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_chat_sessions_user_id_users"),
            nullable=False,
        ),
        sa.Column("title", sa.String(255)),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        *TIMESTAMPS,
    )
    op.create_index(
        "ix_chat_sessions_user_id_updated_at", "chat_sessions", ["user_id", "updated_at"]
    )

    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "chat_sessions.id", ondelete="CASCADE", name="fk_messages_session_id_chat_sessions"
            ),
            nullable=False,
        ),
        sa.Column("role", MESSAGE_ROLE, nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("rewritten_query", sa.Text()),
        sa.Column(
            "citations", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("chunking_method", sa.String(20)),
        sa.Column("model", sa.String(100)),
        sa.Column("latency_ms", postgresql.JSONB()),
        sa.Column("usage", postgresql.JSONB()),
        sa.Column("status", MESSAGE_STATUS, server_default="complete", nullable=False),
        *TIMESTAMPS,
    )
    op.create_index("ix_messages_session_id", "messages", ["session_id"])

    op.create_table(
        "message_contexts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "messages.id", ondelete="CASCADE", name="fk_message_contexts_message_id_messages"
            ),
            nullable=False,
        ),
        sa.Column("chunk_id", sa.String(64), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("dense_rank", sa.Integer()),
        sa.Column("bm25_rank", sa.Integer()),
        sa.Column("rrf_score", sa.Float(), nullable=False),
        sa.Column("text_snapshot", sa.Text(), nullable=False),
        *TIMESTAMPS,
    )
    op.create_index(
        "ix_message_contexts_message_id_rank", "message_contexts", ["message_id", "rank"]
    )

    op.create_table(
        "feedback",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "messages.id", ondelete="CASCADE", name="fk_feedback_message_id_messages"
            ),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_feedback_user_id_users"),
            nullable=False,
        ),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text()),
        *TIMESTAMPS,
        sa.UniqueConstraint("message_id", name="uq_feedback_message_id"),
        sa.CheckConstraint("rating IN (1, -1)", name="ck_feedback_rating_values"),
    )
    op.create_index("ix_feedback_user_id", "feedback", ["user_id"])

    op.create_table(
        "evaluation_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("run_type", EVALUATION_RUN_TYPE, nullable=False),
        sa.Column("run_key", sa.String(255), nullable=False),
        sa.Column(
            "methods",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("config", postgresql.JSONB()),
        sa.Column("summary", postgresql.JSONB()),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        *TIMESTAMPS,
        sa.UniqueConstraint("run_key", name="uq_evaluation_runs_run_key"),
    )

    op.create_table(
        "evaluation_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "evaluation_runs.id",
                ondelete="CASCADE",
                name="fk_evaluation_results_run_id_evaluation_runs",
            ),
            nullable=False,
        ),
        sa.Column("method", sa.String(20), nullable=False),
        sa.Column("question_id", sa.String(64)),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "messages.id", ondelete="SET NULL", name="fk_evaluation_results_message_id_messages"
            ),
        ),
        sa.Column(
            "metrics", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        *TIMESTAMPS,
    )
    op.create_index("ix_evaluation_results_run_id", "evaluation_results", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_evaluation_results_run_id", table_name="evaluation_results")
    op.drop_table("evaluation_results")
    op.drop_table("evaluation_runs")

    op.drop_index("ix_feedback_user_id", table_name="feedback")
    op.drop_table("feedback")

    op.drop_index("ix_message_contexts_message_id_rank", table_name="message_contexts")
    op.drop_table("message_contexts")

    op.drop_index("ix_messages_session_id", table_name="messages")
    op.drop_table("messages")

    op.drop_index("ix_chat_sessions_user_id_updated_at", table_name="chat_sessions")
    op.drop_table("chat_sessions")

    op.drop_index("ix_chunks_method", table_name="chunks")
    op.drop_index("ix_chunks_document_id_method_index", table_name="chunks")
    op.drop_table("chunks")

    op.drop_index("ix_ingestion_jobs_document_id", table_name="ingestion_jobs")
    op.drop_table("ingestion_jobs")

    op.drop_index("ix_documents_sha256", table_name="documents")
    op.drop_table("documents")

    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")

    op.drop_table("users")

    bind = op.get_bind()
    for enum in reversed(ENUMS):
        enum.drop(bind, checkfirst=True)
