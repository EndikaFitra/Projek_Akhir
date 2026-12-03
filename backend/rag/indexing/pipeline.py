"""Index chunks into the dense (Chroma) and sparse (BM25) stores (TASK-06).

Input: ``artifacts/chunks/{method}.jsonl`` from `rag.cli chunk`.
Outputs:

* Chroma collection ``chunks_{method}`` (idempotent upsert of `Chunk.chunk_id`).
* ``artifacts/bm25/{method}.pkl`` (full rebuild on every run — `BM25Index.save`).
* ``artifacts/index/manifest.json`` — per-method counts (chunks, Chroma vectors, BM25
  entries, stale vectors deleted), BM25 file hash and the indexing parameters.

Running `index` again on the same chunks leaves the collection size unchanged.
"""

import hashlib
import json
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from rag.chunking.base import Chunk
from rag.config import RAGConfig
from rag.embedding.embedder import Embedder, get_embedder
from rag.stores.bm25_store import BM25Index, build_index
from rag.stores.chroma_store import ChromaStore

INDEX_MANIFEST = "manifest.json"


def load_chunks(path: Path) -> list[Chunk]:
    """Read a chunk JSONL file written by `rag.cli chunk`.

    Raises:
        FileNotFoundError: If ``path`` does not exist (run `rag.cli chunk` first).
    """
    if not path.is_file():
        raise FileNotFoundError(f"{path} tidak ada — jalankan `rag.cli chunk --method ...` dulu")
    chunks: list[Chunk] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                chunks.append(Chunk(**json.loads(line)))
    return chunks


def file_sha256(path: Path) -> str:
    """SHA-256 digest of a file's bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class IndexResult:
    """Outcome of indexing one chunking method."""

    method: str
    n_chunks: int
    n_chroma: int
    n_bm25: int
    n_deleted: int
    bm25_path: Path
    seconds: float


def index_method(
    method: str,
    chunks: Sequence[Chunk],
    *,
    config: RAGConfig | None = None,
    store: ChromaStore | None = None,
    embedder: Embedder | None = None,
) -> IndexResult:
    """Embed and index ``chunks`` for one method (dense + sparse).

    Args:
        method: Chunking method name (must match ``chunk.method``).
        chunks: Chunks from ``{method}.jsonl``.
        config: Pipeline configuration.
        store: Chroma store (defaults to the configured HTTP server).
        embedder: Embedder (defaults to the cached bge-m3 instance).

    Returns:
        Counts before/after indexing.

    Raises:
        ValueError: If a chunk belongs to another method.
    """
    cfg = config or RAGConfig()
    wrong = next((c.method for c in chunks if c.method != method), None)
    if wrong is not None:
        raise ValueError(f"chunk method {wrong!r} tidak cocok dengan {method!r}")

    ordered = sorted(chunks, key=lambda c: (c.doc_id, c.index))
    started = time.perf_counter()
    chroma = store if store is not None else ChromaStore.http(method, cfg)
    keep_ids = [c.chunk_id for c in ordered]
    n_deleted = chroma.delete_stale(keep_ids)

    if ordered:
        vectors = (
            embedder
            or get_embedder(cfg.embedding_model, cfg.embedding_device, cfg.embedding_batch_size)
        ).embed_documents([c.text for c in ordered])
        chroma.upsert(ordered, vectors, batch_size=cfg.chroma_batch_size)

    bm25_path = cfg.bm25_dir / f"{method}.pkl"
    bm25: BM25Index = build_index(method, ordered, k1=cfg.bm25_k1, b=cfg.bm25_b)
    bm25.save(bm25_path)

    return IndexResult(
        method=method,
        n_chunks=len(ordered),
        n_chroma=chroma.count(),
        n_bm25=len(bm25),
        n_deleted=n_deleted,
        bm25_path=bm25_path,
        seconds=round(time.perf_counter() - started, 1),
    )


def update_index_manifest(
    index_dir: Path,
    results: Iterable[IndexResult],
    config: RAGConfig,
    chunks_dir: Path,
) -> Path:
    """Merge ``results`` into ``index_dir/manifest.json`` and return its path."""
    path = index_dir / INDEX_MANIFEST
    manifest: dict[str, Any] = {}
    if path.is_file():
        manifest = json.loads(path.read_text(encoding="utf-8"))
    methods: dict[str, Any] = manifest.get("methods", {})
    now = datetime.now(UTC).isoformat(timespec="seconds")
    for r in results:
        chunks_file = chunks_dir / f"{r.method}.jsonl"
        methods[r.method] = {
            "collection": f"chunks_{r.method}",
            "chunks_file": chunks_file.name,
            "chunks_sha256": file_sha256(chunks_file) if chunks_file.is_file() else None,
            "n_chunks": r.n_chunks,
            "n_chroma": r.n_chroma,
            "n_bm25": r.n_bm25,
            "n_deleted": r.n_deleted,
            "bm25_file": r.bm25_path.name,
            "bm25_sha256": file_sha256(r.bm25_path),
            "seconds": r.seconds,
            "created_at": now,
        }
    manifest["params"] = {
        "embedding_model": config.embedding_model,
        "chroma_host": config.chroma_host,
        "chroma_port": config.chroma_port,
        "chroma_batch_size": config.chroma_batch_size,
        "bm25_k1": config.bm25_k1,
        "bm25_b": config.bm25_b,
    }
    manifest["methods"] = dict(sorted(methods.items()))
    index_dir.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def index_methods(
    methods: Sequence[str],
    *,
    config: RAGConfig | None = None,
    chunks_dir: Path | None = None,
    store_factory: Callable[[str, RAGConfig], ChromaStore] | None = None,
    embedder: Embedder | None = None,
) -> tuple[list[IndexResult], Path]:
    """Index every method from ``chunks_dir`` and write the index manifest.

    Args:
        methods: Chunking methods to index.
        config: Pipeline configuration.
        chunks_dir: Directory of ``{method}.jsonl`` (default ``artifacts/chunks``).
        store_factory: Builds the Chroma store for a method (tests inject a local client).
        embedder: Shared embedder (tests inject a fake).

    Returns:
        Per-method results and the manifest path.
    """
    cfg = config or RAGConfig()
    source_dir = chunks_dir if chunks_dir is not None else cfg.chunks_dir
    make_store = store_factory or (lambda method, conf: ChromaStore.http(method, conf))
    loaded = [(method, load_chunks(source_dir / f"{method}.jsonl")) for method in methods]
    shared_embedder = embedder or get_embedder(
        cfg.embedding_model, cfg.embedding_device, cfg.embedding_batch_size
    )
    results: list[IndexResult] = []
    for method, chunks in loaded:
        results.append(
            index_method(
                method,
                chunks,
                config=cfg,
                store=make_store(method, cfg),
                embedder=shared_embedder,
            )
        )
    manifest = update_index_manifest(cfg.index_dir, results, cfg, source_dir)
    return results, manifest
