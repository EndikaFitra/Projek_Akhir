"""Builds (and caches) the RAG pipeline used by the chat API.

The retriever is assembled from PostgreSQL (chunk text + metadata, active documents only),
the Chroma collection of the active chunking method and the BM25 index file rebuilt by
`app.services.ingestion`. Rebuilding is skipped while the chunk count and the newest
`updated_at` of chunks/documents are unchanged, so a conversation does not reload 2000
chunks on every message.
"""

from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core import runtime
from app.core.config import ChunkingMethod, Settings, get_settings
from app.core.errors import ApiError
from app.models.document import Chunk, Document
from app.models.enums import ChunkMethod
from rag.chunking.base import Chunk as RagChunk
from rag.config import RAGConfig
from rag.embedding.embedder import get_embedder
from rag.generation.llm import MissingLLMKeyError, get_chat_model
from rag.pipeline import RAGPipeline
from rag.retrieval.dense import DenseRetriever
from rag.retrieval.hybrid import HybridRetriever
from rag.retrieval.sparse import SparseRetriever
from rag.stores.bm25_store import BM25Index, build_index
from rag.stores.chroma_store import ChromaStore


def rag_config(settings: Settings | None = None) -> RAGConfig:
    """RAG parameters shared with the offline experiment, driven by `.env`."""
    cfg = settings or get_settings()
    return RAGConfig(
        artifacts_dir=cfg.ARTIFACTS_DIR,
        embedding_model=cfg.EMBEDDING_MODEL,
        embedding_device=cfg.EMBEDDING_DEVICE,
        chroma_host=cfg.CHROMA_HOST,
        chroma_port=cfg.CHROMA_PORT,
        retrieval_top_k_dense=cfg.RETRIEVAL_TOP_K_DENSE,
        retrieval_top_k_sparse=cfg.RETRIEVAL_TOP_K_SPARSE,
        retrieval_final_k=cfg.RETRIEVAL_FINAL_K,
        rrf_k=cfg.RRF_K,
        llm_base_url=cfg.LLM_BASE_URL,
        llm_api_key=cfg.LLM_API_KEY.get_secret_value(),
        llm_model=cfg.LLM_MODEL,
        llm_temperature=cfg.LLM_TEMPERATURE,
        llm_timeout=cfg.LLM_TIMEOUT_SECONDS,
        llm_max_retries=cfg.LLM_MAX_RETRIES,
    )


@dataclass(frozen=True)
class _CacheKey:
    """What the cached pipeline was built from."""

    method: str
    n_chunks: int
    chunks_updated: datetime | None
    documents_updated: datetime | None


@dataclass
class PipelineProvider:
    """Process-wide pipeline cache (one method at a time).

    Args:
        settings: Application settings (also injected in tests).
    """

    settings: Settings
    _pipeline: RAGPipeline | None = field(default=None, init=False, repr=False)
    _key: _CacheKey | None = field(default=None, init=False, repr=False)

    async def fingerprint(self, session: AsyncSession, method: ChunkMethod) -> _CacheKey:
        """Chunk count and newest timestamps for one method."""
        chunk_row = (
            await session.execute(
                select(func.count(Chunk.id), func.max(Chunk.updated_at)).where(
                    Chunk.method == method
                )
            )
        ).one()
        document_updated = await session.scalar(select(func.max(Document.updated_at)))
        return _CacheKey(
            method=method.value,
            n_chunks=int(chunk_row[0] or 0),
            chunks_updated=chunk_row[1],
            documents_updated=document_updated,
        )

    async def get(self, session: AsyncSession, method: ChunkMethod) -> RAGPipeline:
        """Return the pipeline for ``method``, rebuilding it when the corpus changed.

        Raises:
            ApiError: 503 `KNOWLEDGE_BASE_EMPTY` (no chunks) or `LLM_UNAVAILABLE`
                (missing `LLM_API_KEY`).
        """
        key = await self.fingerprint(session, method)
        if self._pipeline is not None and key == self._key:
            return self._pipeline
        if key.n_chunks == 0:
            raise ApiError(
                503,
                "KNOWLEDGE_BASE_EMPTY",
                "Belum ada dokumen aktif yang terindeks untuk metode ini",
                {"method": method.value},
            )
        pipeline = await self._build(session, method)
        self._pipeline = pipeline
        self._key = key
        return pipeline

    async def _build(self, session: AsyncSession, method: ChunkMethod) -> RAGPipeline:
        config = rag_config(self.settings)
        rows = await self._chunk_rows(session, method)
        chunks = [
            RagChunk(
                chunk_id=row.id,
                doc_id=document.doc_key,
                method=method.value,
                index=row.index,
                text=row.text,
                metadata={
                    "title": document.title,
                    "category": document.category,
                    "year": document.year,
                    "source_url": document.source_url,
                    "heading_path": row.heading_path,
                    "bab": row.bab,
                    "pasal": row.pasal,
                    "ayat": row.ayat,
                    "n_tokens": row.n_tokens,
                },
            )
            for row, document in rows
        ]
        bm25_path = config.bm25_dir / f"{method.value}.pkl"
        bm25 = await run_in_threadpool(_load_or_build_bm25, bm25_path, method.value, chunks, config)
        embedder = get_embedder(
            config.embedding_model, config.embedding_device, config.embedding_batch_size
        )
        hybrid = HybridRetriever(
            chunks,
            DenseRetriever(ChromaStore.http(method.value, config), embedder),
            SparseRetriever(bm25),
            rrf_k=config.rrf_k,
            final_k=config.retrieval_final_k,
            top_k_dense=config.retrieval_top_k_dense,
            top_k_sparse=config.retrieval_top_k_sparse,
        )
        try:
            llm = get_chat_model(config, streaming=True)
        except MissingLLMKeyError as exc:
            raise ApiError(503, "LLM_UNAVAILABLE", str(exc)) from exc
        return RAGPipeline(hybrid, llm, method=method.value)

    @staticmethod
    async def _chunk_rows(
        session: AsyncSession, method: ChunkMethod
    ) -> list[tuple[Chunk, Document]]:
        stmt = (
            select(Chunk, Document)
            .join(Document, Chunk.document_id == Document.id)
            .where(Chunk.method == method, Document.is_active.is_(True))
            .order_by(Chunk.document_id, Chunk.index)
        )
        return [(row[0], row[1]) for row in await session.execute(stmt)]


def _load_or_build_bm25(
    path: Path, method: str, chunks: list[RagChunk], config: RAGConfig
) -> BM25Index:
    """Use the persisted index when it exists, otherwise fit it from the DB chunks."""
    if path.is_file():
        try:
            return BM25Index.load(path)
        except Exception:  # stale/unreadable file: rebuild below
            pass
    index = build_index(method, chunks, k1=config.bm25_k1, b=config.bm25_b)
    path.parent.mkdir(parents=True, exist_ok=True)
    index.save(path)
    return index


def active_method(settings: Settings | None = None) -> ChunkMethod:
    """Effective chunking method (admin override, else `ACTIVE_CHUNKING_METHOD`)."""
    cfg: ChunkingMethod = (settings or get_settings()).ACTIVE_CHUNKING_METHOD
    return runtime.active_method(cfg)


async def indexed_methods(session: AsyncSession) -> list[ChunkMethod]:
    """Chunking methods that have at least one chunk on an active document."""
    stmt = (
        select(Chunk.method)
        .join(Document, Chunk.document_id == Document.id)
        .where(Document.is_active.is_(True))
        .distinct()
        .order_by(Chunk.method)
    )
    return list(await session.scalars(stmt))


@lru_cache
def get_pipeline_provider() -> PipelineProvider:
    """Process-wide provider (tests override the FastAPI dependency instead)."""
    return PipelineProvider(settings=get_settings())
