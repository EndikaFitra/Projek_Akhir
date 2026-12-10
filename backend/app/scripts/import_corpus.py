"""Bulk-import the markdown corpus into PostgreSQL + Chroma + BM25 (FR-DOC-7).

Run with::

    uv run python -m app.scripts.import_corpus --method hierarchical
    uv run python -m app.scripts.import_corpus --method all --limit 5

The corpus is read from ``artifacts/corpus/documents.jsonl`` when present (produced by
`rag.cli normalize`); otherwise it is built from ``data/documents/*.md`` first. Each
document goes through the same `ingestion.run_job` path as an admin upload, so the stored
chunks and vectors are identical to the experiment artifacts. The BM25 file is rebuilt
once at the end instead of per document.

Idempotent: documents already ``ready`` with the same content and method are skipped
unless ``--force`` is passed.
"""

import argparse
import asyncio
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_engine, get_sessionmaker
from app.models.document import Document
from app.models.enums import ChunkMethod, DocumentStatus, SourceType
from app.repositories import documents as repo
from app.services import ingestion
from app.services.ingestion import IngestionDeps
from rag.chunking.pipeline import load_corpus
from rag.config import REPO_ROOT, RAGConfig
from rag.corpus.build import build_corpus
from rag.corpus.types import CorpusDocument


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Command-line options."""
    parser = argparse.ArgumentParser(description="Impor korpus markdown ke database + indeks.")
    parser.add_argument(
        "--method",
        default=get_settings().ACTIVE_CHUNKING_METHOD,
        choices=[*[m.value for m in ChunkMethod], "all"],
        help="Metode chunking (default: ACTIVE_CHUNKING_METHOD).",
    )
    parser.add_argument("--limit", type=int, default=None, help="Batasi jumlah dokumen.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Proses ulang dokumen yang sudah ready (default: lewati).",
    )
    return parser.parse_args(argv)


def load_documents() -> list[CorpusDocument]:
    """Corpus from artifacts when available, otherwise built from `data/documents`."""
    config = RAGConfig(artifacts_dir=get_settings().ARTIFACTS_DIR)
    if (config.corpus_dir / "documents.jsonl").is_file():
        return load_corpus(config.corpus_dir)
    result = build_corpus(config)
    return [doc for doc in result.documents if doc.duplicate_of is None]


async def import_documents(
    documents: list[CorpusDocument],
    methods: list[ChunkMethod],
    *,
    force: bool,
    deps: IngestionDeps | None = None,
    session: AsyncSession | None = None,
) -> dict[str, int]:
    """Upsert every document and run the ingestion pipeline for each method.

    Args:
        documents: Non-duplicate corpus documents.
        methods: Chunking methods to index.
        force: Reprocess documents that are already ``ready``.
        deps: Pipeline collaborators (defaults to the real models/Chroma server).
        session: Session to use (tests pass the rolled-back fixture session).

    Returns:
        Counters per outcome (``imported``, ``skipped``, ``failed``).
    """
    pipeline_deps = deps or ingestion.default_deps(get_settings())
    if session is not None:
        return await _import_with(session, documents, methods, force=force, deps=pipeline_deps)
    async with get_sessionmaker()() as owned:
        return await _import_with(owned, documents, methods, force=force, deps=pipeline_deps)


async def _import_with(
    session: AsyncSession,
    documents: list[CorpusDocument],
    methods: list[ChunkMethod],
    *,
    force: bool,
    deps: IngestionDeps,
) -> dict[str, int]:
    counts = {"imported": 0, "skipped": 0, "failed": 0}
    for position, doc in enumerate(documents, start=1):
        source_path = Path(doc.source_file)
        if not source_path.is_absolute():
            source_path = REPO_ROOT / source_path
        for method in methods:
            existing = await repo.get_by_doc_key(session, doc.doc_id)
            if (
                existing is not None
                and not force
                and existing.status is DocumentStatus.READY
                and existing.chunking_method is method
                and existing.sha256 == doc.sha256
            ):
                counts["skipped"] += 1
                continue
            if existing is None:
                existing = Document(
                    doc_key=doc.doc_id,
                    title=doc.title,
                    category=doc.category,
                    year=doc.year,
                    source_type=SourceType.CORPUS_MD,
                    file_path=str(source_path),
                    source_url=doc.source_url,
                    sha256=doc.sha256,
                    chunking_method=method,
                    status=DocumentStatus.UPLOADED,
                )
                await repo.create(session, existing)
            else:
                existing.title = doc.title
                existing.category = doc.category
                existing.year = doc.year
                existing.file_path = str(source_path)
                existing.source_url = doc.source_url
                existing.sha256 = doc.sha256
                existing.chunking_method = method
                existing.status = DocumentStatus.UPLOADED
                existing.error_message = None
            job = await repo.create_job(session, existing.id)
            await session.commit()
            await ingestion.run_job(session, job_id=job.id, deps=deps, rebuild_index=False)
            finished = await repo.get_job(session, job.id)
            if finished is not None and finished.status == "completed":
                counts["imported"] += 1
            else:
                counts["failed"] += 1
        if position % 10 == 0 or position == len(documents):
            print(
                f"[{position}/{len(documents)}] imported={counts['imported']} "
                f"skipped={counts['skipped']} failed={counts['failed']}",
                flush=True,
            )
    for method in methods:
        await ingestion.rebuild_bm25(session, method, deps)
        await session.commit()
    return counts
    return counts


async def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    args = parse_args(argv)
    methods = list(ChunkMethod) if args.method == "all" else [ChunkMethod(args.method)]
    documents = load_documents()
    if args.limit is not None:
        documents = documents[: max(0, args.limit)]
    print(f"korpus: {len(documents)} dokumen; metode: {', '.join(m.value for m in methods)}")
    counts = await import_documents(documents, methods, force=args.force)
    print(f"selesai: {counts}")
    await get_engine().dispose()
    return 0 if counts["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
