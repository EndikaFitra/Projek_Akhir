"""Database access for `documents`, `ingestion_jobs` and `chunks` (no commits here)."""

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Chunk, Document, IngestionJob
from app.models.enums import ChunkMethod, DocumentStatus


async def get_by_id(session: AsyncSession, document_id: uuid.UUID) -> Document | None:
    """Load a document by primary key."""
    return await session.get(Document, document_id)


async def get_by_doc_key(session: AsyncSession, doc_key: str) -> Document | None:
    """Load a document by its stable `doc_key`."""
    return (
        await session.execute(select(Document).where(Document.doc_key == doc_key))
    ).scalar_one_or_none()


async def get_by_sha256(session: AsyncSession, sha256: str) -> Document | None:
    """First document with the given file digest (uploads are de-duplicated by content)."""
    return (
        await session.execute(select(Document).where(Document.sha256 == sha256).limit(1))
    ).scalar_one_or_none()


async def list_documents(
    session: AsyncSession,
    *,
    q: str | None = None,
    status: DocumentStatus | None = None,
    category: str | None = None,
    method: ChunkMethod | None = None,
    page: int = 1,
    size: int = 20,
) -> tuple[list[Document], int]:
    """Filtered page of documents and the total number of matches."""
    stmt = select(Document)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(Document.title.ilike(pattern) | Document.doc_key.ilike(pattern))
    if status is not None:
        stmt = stmt.where(Document.status == status)
    if category is not None:
        stmt = stmt.where(Document.category == category)
    if method is not None:
        stmt = stmt.where(Document.chunking_method == method)
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    stmt = (
        stmt.order_by(Document.created_at.desc(), Document.title)
        .offset((page - 1) * size)
        .limit(size)
    )
    items = list((await session.execute(stmt)).scalars().all())
    return items, total


async def create(session: AsyncSession, document: Document) -> Document:
    """Persist a new document row."""
    session.add(document)
    await session.flush()
    return document


async def remove(session: AsyncSession, document: Document) -> None:
    """Delete a document (chunks and jobs cascade)."""
    await session.delete(document)
    await session.flush()


async def create_job(session: AsyncSession, document_id: uuid.UUID) -> IngestionJob:
    """Insert a queued job for ``document_id``."""
    job = IngestionJob(document_id=document_id, status="pending", stage="queued", progress=0)
    session.add(job)
    await session.flush()
    return job


async def get_job(session: AsyncSession, job_id: uuid.UUID) -> IngestionJob | None:
    """Load an ingestion job by primary key."""
    return await session.get(IngestionJob, job_id)


async def latest_job(session: AsyncSession, document_id: uuid.UUID) -> IngestionJob | None:
    """Most recent ingestion job of a document."""
    return (
        await session.execute(
            select(IngestionJob)
            .where(IngestionJob.document_id == document_id)
            .order_by(IngestionJob.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def active_job(session: AsyncSession, document_id: uuid.UUID) -> IngestionJob | None:
    """A job of ``document_id`` that has not finished yet, if any."""
    return (
        await session.execute(
            select(IngestionJob)
            .where(
                IngestionJob.document_id == document_id,
                IngestionJob.status.in_(("pending", "running")),
            )
            .order_by(IngestionJob.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def list_chunks(
    session: AsyncSession,
    document_id: uuid.UUID,
    *,
    method: ChunkMethod | None = None,
    page: int = 1,
    size: int = 20,
) -> tuple[list[Chunk], int]:
    """Preview page of a document's chunks plus the total count."""
    stmt = select(Chunk).where(Chunk.document_id == document_id)
    if method is not None:
        stmt = stmt.where(Chunk.method == method)
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    stmt = stmt.order_by(Chunk.method, Chunk.index).offset((page - 1) * size).limit(size)
    items = list((await session.execute(stmt)).scalars().all())
    return items, total


async def chunks_for_method(
    session: AsyncSession, method: ChunkMethod, *, active_only: bool = True
) -> list[tuple[Chunk, str]]:
    """``(chunk, doc_key)`` pairs of one method, in document/index order.

    Only chunks of active documents are returned unless ``active_only`` is false.
    """
    stmt = (
        select(Chunk, Document.doc_key)
        .join(Document, Chunk.document_id == Document.id)
        .where(Chunk.method == method)
    )
    if active_only:
        stmt = stmt.where(Document.is_active.is_(True))
    stmt = stmt.order_by(Chunk.document_id, Chunk.index)
    return [(row[0], str(row[1])) for row in await session.execute(stmt)]


async def methods_for_document(session: AsyncSession, document_id: uuid.UUID) -> list[ChunkMethod]:
    """Distinct chunking methods with rows for ``document_id``."""
    rows = await session.execute(
        select(Chunk.method).where(Chunk.document_id == document_id).distinct()
    )
    return sorted((row[0] for row in rows), key=lambda m: m.value)


async def delete_chunks_for_document(session: AsyncSession, document_id: uuid.UUID) -> None:
    """Delete every chunk row of ``document_id`` (all methods)."""
    await session.execute(delete(Chunk).where(Chunk.document_id == document_id))
    await session.flush()


async def methods_in_use(session: AsyncSession) -> list[ChunkMethod]:
    """Distinct chunking methods that currently have chunk rows."""
    rows = await session.execute(select(Chunk.method).distinct())
    return sorted((row[0] for row in rows), key=lambda m: m.value)


async def replace_chunks(
    session: AsyncSession, document_id: uuid.UUID, method: ChunkMethod, chunks: Sequence[Chunk]
) -> int:
    """Delete the document's chunks for ``method`` and insert ``chunks``."""
    await session.execute(
        delete(Chunk).where(Chunk.document_id == document_id, Chunk.method == method)
    )
    for row in chunks:
        session.add(row)
    await session.flush()
    return len(chunks)
