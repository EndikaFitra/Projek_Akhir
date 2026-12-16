"""Document ingestion: upload validation, parse -> normalize -> chunk -> embed -> index.

The pipeline mirrors `rag.cli chunk`/`rag.cli index` but stores everything in PostgreSQL and
the Chroma server instead of JSONL artifacts. Stages and their weights:

``parse`` (10) -> ``normalize`` (25) -> ``chunk`` (40) -> ``embed`` (65) -> ``db`` (80) ->
``bm25`` (90) -> ``ready`` (100).
"""

import hashlib
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.errors import ApiError, ConflictError, NotFoundError
from app.models.document import Chunk, Document, IngestionJob
from app.models.enums import ChunkMethod, DocumentStatus, SourceType
from app.repositories import documents as repo
from rag.chunking.base import Chunk as RagChunk
from rag.chunking.base import Chunker
from rag.chunking.registry import get_chunker
from rag.config import RAGConfig
from rag.corpus.normalizer import normalize_markdown
from rag.corpus.types import CorpusDocument
from rag.embedding.embedder import Embedder, get_embedder
from rag.parsing.mineru import parse_pdf
from rag.stores.bm25_store import BM25Index, build_index
from rag.stores.chroma_store import ChromaStore

logger = structlog.get_logger(__name__)

ALLOWED_SUFFIXES = {".pdf": SourceType.UPLOAD_PDF, ".md": SourceType.UPLOAD_MD}
"""Accepted upload extensions -> `source_type`."""

_SLUG_RE = re.compile(r"[^a-z0-9]+")
MAX_ERROR_CHARS = 2000


@dataclass(frozen=True)
class IngestionDeps:
    """External collaborators of the pipeline (swapped for fakes in tests).

    Attributes:
        config: RAG pipeline parameters (chunk size, embedding model, Chroma host...).
        chunker_factory: ``method -> Chunker``.
        embedder: Object exposing ``embed_documents(list[str]) -> list[list[float]]``.
        store_factory: ``method -> ChromaStore`` (one collection per method).
        pdf_parser: ``path -> markdown`` coroutine.
    """

    config: RAGConfig
    chunker_factory: Callable[[str], Chunker]
    embedder: Embedder
    store_factory: Callable[[str], ChromaStore]
    pdf_parser: Callable[[Path], Awaitable[str]]


def default_deps(settings: Settings | None = None) -> IngestionDeps:
    """Dependencies wired to the real models, Chroma server and MinerU Cloud API."""
    cfg_settings = settings or get_settings()
    config = RAGConfig(
        embedding_model=cfg_settings.EMBEDDING_MODEL,
        embedding_device=cfg_settings.EMBEDDING_DEVICE,
        chroma_host=cfg_settings.CHROMA_HOST,
        chroma_port=cfg_settings.CHROMA_PORT,
        artifacts_dir=cfg_settings.ARTIFACTS_DIR,
    )

    def chunker_factory(method: str) -> Chunker:
        return get_chunker(method, config)

    async def pdf_parser(path: Path) -> str:
        return await parse_pdf(
            path,
            api_key=cfg_settings.MINERU_API_KEY.get_secret_value(),
            base_url=cfg_settings.MINERU_API_BASE_URL,
            model_version=cfg_settings.MINERU_MODEL_VERSION,
            language=cfg_settings.MINERU_LANGUAGE,
            verify_download_ssl=cfg_settings.MINERU_VERIFY_DOWNLOAD_SSL,
        )

    return IngestionDeps(
        config=config,
        chunker_factory=chunker_factory,
        embedder=get_embedder(
            config.embedding_model, config.embedding_device, config.embedding_batch_size
        ),
        store_factory=lambda method: ChromaStore.http(method, config),
        pdf_parser=pdf_parser,
    )


def slugify(value: str) -> str:
    """Lowercase ASCII slug used to derive `doc_key` from a title or filename."""
    slug = _SLUG_RE.sub("-", value.lower()).strip("-")
    return slug or "dokumen"


def _now() -> datetime:
    return datetime.now(UTC)


def _progress(job: IngestionJob, stage: str, progress: int) -> None:
    job.stage = stage
    job.progress = max(job.progress, min(progress, 100))


def _fail_message(exc: BaseException) -> str:
    message = str(exc).strip() or type(exc).__name__
    text = f"{type(exc).__name__}: {message}"
    return text[:MAX_ERROR_CHARS]


# ---------------------------------------------------------------------------- upload


def validate_upload(filename: str, content: bytes, *, max_bytes: int) -> str:
    """Check extension, size and PDF magic bytes.

    Returns:
        The lowercase suffix (``".pdf"`` or ``".md"``).

    Raises:
        ApiError: 422 ``INVALID_FILE`` for unsupported type, empty or oversized file.
    """
    suffix = Path(filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise ApiError(
            422,
            "INVALID_FILE",
            "Format file harus PDF atau Markdown (.md)",
            {"filename": filename},
        )
    if not content:
        raise ApiError(422, "INVALID_FILE", "File kosong")
    if len(content) > max_bytes:
        raise ApiError(
            422,
            "INVALID_FILE",
            f"Ukuran file melebihi batas {max_bytes // (1024 * 1024)} MB",
            {"size": len(content), "max_size": max_bytes},
        )
    if suffix == ".pdf" and not content.startswith(b"%PDF-"):
        raise ApiError(422, "INVALID_FILE", "Isi file bukan PDF yang valid")
    return suffix


async def upload_document(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID | None,
    filename: str,
    content: bytes,
    title: str | None,
    category: str | None,
    year: int | None,
    chunking_method: ChunkMethod | None,
    deps: IngestionDeps,
    settings: Settings | None = None,
) -> tuple[Document, IngestionJob]:
    """Validate and store an upload, then queue an ingestion job.

    Raises:
        ApiError: 422 invalid file, 409 `DOCUMENT_EXISTS` for identical content.
    """
    cfg_settings = settings or get_settings()
    suffix = validate_upload(filename, content, max_bytes=cfg_settings.MAX_UPLOAD_BYTES)
    digest = hashlib.sha256(content).hexdigest()

    existing = await repo.get_by_sha256(session, digest)
    if existing is not None:
        raise ConflictError(
            "DOCUMENT_EXISTS",
            "Dokumen dengan isi yang sama sudah ada",
            {"document_id": str(existing.id)},
        )

    upload_dir = cfg_settings.UPLOAD_DIR
    upload_dir.mkdir(parents=True, exist_ok=True)
    path = upload_dir / f"{digest[:16]}{suffix}"
    if not path.is_file():
        path.write_bytes(content)

    display_title = (title or Path(filename).stem).strip() or Path(filename).stem
    doc_key = f"{slugify(display_title)}-{digest[:8]}"
    if await repo.get_by_doc_key(session, doc_key) is not None:
        doc_key = f"{doc_key}-{uuid.uuid4().hex[:4]}"

    document = Document(
        doc_key=doc_key,
        title=display_title,
        category=category,
        year=year,
        source_type=ALLOWED_SUFFIXES[suffix],
        file_path=str(path),
        sha256=digest,
        chunking_method=chunking_method or ChunkMethod(cfg_settings.ACTIVE_CHUNKING_METHOD),
        status=DocumentStatus.UPLOADED,
        uploaded_by=actor_id,
    )
    await repo.create(session, document)
    job = await repo.create_job(session, document.id)
    await session.commit()
    logger.info("ingestion.queued", document_id=str(document.id), job_id=str(job.id))
    return document, job


# ---------------------------------------------------------------------------- pipeline


def _require_file(path: Path) -> None:
    """Raise if ``path`` is not a readable file (runs in a worker thread)."""
    if not path.is_file():
        raise FileNotFoundError(f"file tidak ditemukan: {path}")


def _read_markdown(path: Path) -> str:
    """Read a markdown/text source as UTF-8 (runs in a worker thread)."""
    _require_file(path)
    return path.read_text(encoding="utf-8", errors="replace")


async def _extract_text(document: Document, deps: IngestionDeps) -> str:
    path = Path(document.file_path)
    if path.suffix.lower() == ".pdf":
        await run_in_threadpool(_require_file, path)
        return await deps.pdf_parser(path)
    return await run_in_threadpool(_read_markdown, path)


def _corpus_document(document: Document, markdown: str) -> CorpusDocument:
    return CorpusDocument(
        doc_id=document.doc_key,
        title=document.title,
        category=document.category,
        year=document.year,
        source_file=document.file_path,
        source_url=document.source_url,
        sha256=document.sha256,
        is_regulation=True,
        duplicate_of=None,
        markdown=markdown,
    )


def _pg_text(value: str) -> str:
    """Drop NUL bytes, which PostgreSQL rejects in ``text`` columns.

    One corpus file (`rencana-strategis-pens-2020-2024.md`) is a PDF conversion
    that kept 0x00 bytes; chunking preserves them, so an insert would fail with
    ``invalid byte sequence for encoding "UTF8": 0x00``.
    """
    return value.replace("\x00", "")


def _chunk_row(chunk: RagChunk, document_id: uuid.UUID, method: ChunkMethod) -> Chunk:
    meta: dict[str, Any] = chunk.metadata
    heading = meta.get("heading_path")
    if isinstance(heading, list | tuple):
        heading = " > ".join(str(part) for part in heading)
    return Chunk(
        id=chunk.chunk_id,
        document_id=document_id,
        method=method,
        index=int(chunk.index),
        text=_pg_text(chunk.text),
        n_tokens=int(meta.get("n_tokens") or 0),
        heading_path=_pg_text(heading) if isinstance(heading, str) else None,
        bab=_pg_text(str(meta["bab"])) if isinstance(meta.get("bab"), str) else None,
        pasal=_pg_text(str(meta["pasal"])) if isinstance(meta.get("pasal"), str) else None,
        ayat=_pg_text(str(meta["ayat"])) if isinstance(meta.get("ayat"), str) else None,
    )


async def rebuild_bm25(session: AsyncSession, method: ChunkMethod, deps: IngestionDeps) -> int:
    """Rebuild ``artifacts/bm25/{method}.pkl`` from the active chunks in PostgreSQL.

    Returns:
        Number of chunks in the new index (0 removes the file).
    """
    rows = await repo.chunks_for_method(session, method, active_only=True)
    path = deps.config.bm25_dir / f"{method.value}.pkl"
    if not rows:
        path.unlink(missing_ok=True)
        return 0
    chunks = [
        RagChunk(
            chunk_id=row.id,
            doc_id=doc_key,
            method=method.value,
            index=row.index,
            text=row.text,
            metadata={},
        )
        for row, doc_key in rows
    ]
    index: BM25Index = await run_in_threadpool(
        build_index, method.value, chunks, k1=deps.config.bm25_k1, b=deps.config.bm25_b
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    await run_in_threadpool(index.save, path)
    return len(index)


async def run_job(
    session: AsyncSession,
    *,
    job_id: uuid.UUID,
    deps: IngestionDeps,
    rebuild_index: bool = True,
) -> None:
    """Execute one ingestion job, recording progress and failures on the row.

    Args:
        session: Session used for every read/write of the job (progress is committed).
        job_id: Job to execute.
        deps: Pipeline collaborators.
        rebuild_index: Rebuild the BM25 file after chunking (bulk import builds it once).
    """
    job = await repo.get_job(session, job_id)
    if job is None:
        logger.warning("ingestion.job_missing", job_id=str(job_id))
        return
    document = await repo.get_by_id(session, job.document_id)
    if document is None:
        job.status = "failed"
        job.stage = "failed"
        job.error_message = "Dokumen tidak ditemukan"
        job.finished_at = _now()
        await session.commit()
        return

    method = document.chunking_method
    job.status = "running"
    job.started_at = _now()
    _progress(job, "parse", 5)
    document.status = DocumentStatus.PARSING
    document.error_message = None
    await session.commit()

    try:
        raw = await _extract_text(document, deps)
        _progress(job, "normalize", 25)
        document.status = DocumentStatus.CHUNKING
        await session.commit()

        normalized = await run_in_threadpool(normalize_markdown, raw)
        corpus_doc = _corpus_document(document, normalized.markdown)

        _progress(job, "chunk", 40)
        await session.commit()
        chunker = deps.chunker_factory(method.value)
        chunks = await run_in_threadpool(chunker.split, corpus_doc)
        if not chunks:
            raise ValueError("chunking tidak menghasilkan chunk")
        _progress(job, "embed", 65)
        document.status = DocumentStatus.INDEXING
        await session.commit()

        store = deps.store_factory(method.value)
        vectors = await run_in_threadpool(
            deps.embedder.embed_documents, [chunk.text for chunk in chunks]
        )
        await run_in_threadpool(store.upsert, chunks, vectors)
        keep = {chunk.chunk_id for chunk in chunks}
        existing = await run_in_threadpool(store.ids_for_document, document.doc_key)
        stale = [chunk_id for chunk_id in existing if chunk_id not in keep]
        if stale:
            await run_in_threadpool(store.delete_ids, stale)

        _progress(job, "db", 80)
        rows = [_chunk_row(chunk, document.id, method) for chunk in chunks]
        await repo.replace_chunks(session, document.id, method, rows)
        document.chunk_count = len(rows)
        document.status = DocumentStatus.READY
        await session.commit()

        _progress(job, "bm25", 90)
        await session.commit()
        n_indexed = await rebuild_bm25(session, method, deps) if rebuild_index else len(rows)

        _progress(job, "ready", 100)
        job.status = "completed"
        job.finished_at = _now()
        job.log = {"chunks": len(rows), "bm25": n_indexed, "method": method.value}
        await session.commit()
        logger.info(
            "ingestion.ready",
            document_id=str(document.id),
            job_id=str(job.id),
            chunks=len(rows),
        )
    except Exception as exc:
        await session.rollback()
        logger.warning("ingestion.failed", job_id=str(job_id), error=repr(exc))
        job = await repo.get_job(session, job_id)
        document = await repo.get_by_id(session, job.document_id) if job else None
        if job is not None:
            job.status = "failed"
            job.stage = "failed"
            job.error_message = _fail_message(exc)
            job.finished_at = _now()
        if document is not None:
            document.status = DocumentStatus.FAILED
            document.error_message = _fail_message(exc)
        await session.commit()


# ---------------------------------------------------------------------------- mutations


async def get_document_or_404(session: AsyncSession, document_id: uuid.UUID) -> Document:
    """Load a document or raise `NOT_FOUND`."""
    document = await repo.get_by_id(session, document_id)
    if document is None:
        raise NotFoundError("Dokumen tidak ditemukan")
    return document


async def queue_reindex(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    method: ChunkMethod | None = None,
) -> tuple[Document, IngestionJob]:
    """Queue a new job for an existing document, optionally switching method."""
    document = await get_document_or_404(session, document_id)
    if await repo.active_job(session, document_id) is not None:
        raise ConflictError(
            "JOB_IN_PROGRESS", "Masih ada job ingestion yang berjalan untuk dokumen ini"
        )
    if method is not None:
        document.chunking_method = method
    document.status = DocumentStatus.UPLOADED
    document.error_message = None
    job = await repo.create_job(session, document.id)
    await session.commit()
    return document, job


async def update_document(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    title: str | None,
    category: str | None,
    year: int | None,
    is_active: bool | None,
    deps: IngestionDeps,
) -> Document:
    """Patch metadata; an `is_active` change is mirrored in Chroma and BM25."""
    document = await get_document_or_404(session, document_id)
    if title is not None:
        document.title = title.strip()
    if category is not None:
        document.category = category.strip() or None
    if year is not None:
        document.year = year
    rebuild = False
    if is_active is not None and is_active != document.is_active:
        document.is_active = is_active
        rebuild = True
        store = deps.store_factory(document.chunking_method.value)
        await run_in_threadpool(store.set_document_active, document.doc_key, is_active)
    await session.commit()
    if rebuild:
        await rebuild_bm25(session, document.chunking_method, deps)
        await session.commit()
    return document


async def delete_document(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    deps: IngestionDeps,
) -> None:
    """Remove the document from PostgreSQL, Chroma and BM25."""
    document = await get_document_or_404(session, document_id)
    methods = set(await repo.methods_for_document(session, document_id))
    if not methods:
        methods = {document.chunking_method}
    for method in methods:
        store = deps.store_factory(method.value)
        await run_in_threadpool(store.delete_by_doc, [document.doc_key])
    await repo.remove(session, document)
    await session.commit()
    for method in methods:
        await rebuild_bm25(session, method, deps)
    await session.commit()
    logger.info("ingestion.deleted", document_id=str(document_id))


async def replace_file(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    filename: str,
    content: bytes,
    deps: IngestionDeps,
    settings: Settings | None = None,
) -> tuple[Document, IngestionJob]:
    """Swap the source file of a document and queue a reindex."""
    cfg_settings = settings or get_settings()
    document = await get_document_or_404(session, document_id)
    suffix = validate_upload(filename, content, max_bytes=cfg_settings.MAX_UPLOAD_BYTES)
    digest = hashlib.sha256(content).hexdigest()
    duplicate = await repo.get_by_sha256(session, digest)
    if duplicate is not None and duplicate.id != document.id:
        raise ConflictError(
            "DOCUMENT_EXISTS",
            "Dokumen dengan isi yang sama sudah ada",
            {"document_id": str(duplicate.id)},
        )

    upload_dir = cfg_settings.UPLOAD_DIR
    upload_dir.mkdir(parents=True, exist_ok=True)
    path = upload_dir / f"{digest[:16]}{suffix}"
    if not path.is_file():
        path.write_bytes(content)

    old_path = Path(document.file_path)
    method = document.chunking_method
    methods = set(await repo.methods_for_document(session, document_id)) or {method}
    for row_method in methods:
        store = deps.store_factory(row_method.value)
        await run_in_threadpool(store.delete_by_doc, [document.doc_key])

    document.file_path = str(path)
    document.sha256 = digest
    document.source_type = ALLOWED_SUFFIXES[suffix]
    document.status = DocumentStatus.UPLOADED
    document.error_message = None
    document.chunk_count = 0
    await repo.delete_chunks_for_document(session, document_id)
    job = await repo.create_job(session, document.id)
    await session.commit()
    if old_path != path:
        await run_in_threadpool(Path.unlink, old_path, True)
    logger.info("ingestion.file_replaced", document_id=str(document_id), job_id=str(job.id))
    return document, job
