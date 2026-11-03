"""Chunk the normalized corpus and write per-method artifacts (docs/RAG_PIPELINE.md § 2.4).

Inputs: ``artifacts/corpus/documents.jsonl`` (+ its ``manifest.json`` for the digest).
Outputs in ``artifacts/chunks/``:

* ``{method}.jsonl`` — one `Chunk` per line, documents in ``doc_id`` order.
* ``manifest.json`` — per-method statistics (chunk count, token mean/median/p95/min/max,
  chunks below the minimum), chunking parameters and the source ``corpus_digest``.
  Running a subset of methods keeps the other methods' entries.

Documents with ``duplicate_of`` set are skipped (PRD D3: only non-duplicates are indexed).
"""

import hashlib
import json
import statistics
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from rag.chunking.base import Chunk, Chunker
from rag.config import RAGConfig
from rag.corpus.types import CorpusDocument

CHUNKS_MANIFEST = "manifest.json"


def load_corpus(corpus_dir: Path, *, include_duplicates: bool = False) -> list[CorpusDocument]:
    """Read ``documents.jsonl`` from ``corpus_dir`` (non-duplicates by default).

    Raises:
        FileNotFoundError: If the corpus has not been built (`rag.cli normalize`).
    """
    path = corpus_dir / "documents.jsonl"
    if not path.is_file():
        raise FileNotFoundError(f"{path} tidak ada — jalankan `rag.cli normalize` dulu")
    docs: list[CorpusDocument] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                doc = CorpusDocument.model_validate_json(line)
                if include_duplicates or doc.duplicate_of is None:
                    docs.append(doc)
    return docs


def corpus_digest(corpus_dir: Path) -> str | None:
    """``corpus_digest`` from the corpus manifest, if present."""
    path = corpus_dir / "manifest.json"
    if not path.is_file():
        return None
    value = json.loads(path.read_text(encoding="utf-8")).get("corpus_digest")
    return str(value) if value is not None else None


def chunk_to_json(chunk: Chunk) -> str:
    """One JSONL line for ``chunk`` (UTF-8, ``ensure_ascii=False``)."""
    return json.dumps(asdict(chunk), ensure_ascii=False)


def token_stats(n_tokens: list[int], min_tokens: int) -> dict[str, Any]:
    """Count / mean / median / p95 / min / max of chunk token counts."""
    if not n_tokens:
        return {"n_chunks": 0}
    ordered = sorted(n_tokens)
    p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]
    return {
        "n_chunks": len(ordered),
        "tokens_mean": round(statistics.fmean(ordered), 1),
        "tokens_median": statistics.median(ordered),
        "tokens_p95": p95,
        "tokens_min": ordered[0],
        "tokens_max": ordered[-1],
        "below_min": sum(1 for t in ordered if t < min_tokens),
    }


@dataclass
class MethodResult:
    """Outcome of chunking the corpus with one method."""

    method: str
    path: Path
    n_documents: int
    stats: dict[str, Any]
    sha256: str
    seconds: float
    failures: list[tuple[str, str]] = field(default_factory=list)


def chunk_corpus(
    documents: Iterable[CorpusDocument],
    chunker: Chunker,
    out_path: Path,
    config: RAGConfig,
    progress: Callable[[int, int], None] | None = None,
) -> MethodResult:
    """Chunk all ``documents`` with ``chunker`` and write ``out_path`` (JSONL).

    A document that raises is recorded in ``failures`` and skipped; the rest continue.
    """
    docs = sorted(documents, key=lambda d: d.doc_id)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    digest = hashlib.sha256()
    n_tokens: list[int] = []
    failures: list[tuple[str, str]] = []
    started = time.perf_counter()
    with tmp.open("w", encoding="utf-8") as fh:
        for i, doc in enumerate(docs, start=1):
            try:
                chunks = chunker.split(doc)
            except Exception as exc:
                failures.append((doc.doc_id, f"{type(exc).__name__}: {exc}"))
                continue
            for chunk in chunks:
                line = chunk_to_json(chunk) + "\n"
                fh.write(line)
                digest.update(line.encode("utf-8"))
                n_tokens.append(int(chunk.metadata["n_tokens"]))
            if progress is not None:
                progress(i, len(docs))
    tmp.replace(out_path)
    return MethodResult(
        method=chunker.name,
        path=out_path,
        n_documents=len(docs) - len(failures),
        stats=token_stats(n_tokens, config.min_chunk_tokens),
        sha256=digest.hexdigest(),
        seconds=round(time.perf_counter() - started, 1),
        failures=failures,
    )


def update_manifest(
    chunks_dir: Path, results: list[MethodResult], config: RAGConfig, source_digest: str | None
) -> Path:
    """Merge ``results`` into ``chunks_dir/manifest.json`` and return its path."""
    path = chunks_dir / CHUNKS_MANIFEST
    manifest: dict[str, Any] = {}
    if path.is_file():
        manifest = json.loads(path.read_text(encoding="utf-8"))
    methods: dict[str, Any] = manifest.get("methods", {})
    now = datetime.now(UTC).isoformat(timespec="seconds")
    for r in results:
        methods[r.method] = {
            "file": r.path.name,
            "sha256": r.sha256,
            "n_documents": r.n_documents,
            **r.stats,
            "n_failed": len(r.failures),
            "seconds": r.seconds,
            "corpus_digest": source_digest,
            "created_at": now,
        }
    manifest["params"] = {
        "chunk_size": config.chunk_size,
        "chunk_overlap": config.chunk_overlap,
        "min_chunk_tokens": config.min_chunk_tokens,
        "tokenizer": "cl100k_base",
    }
    manifest["methods"] = dict(sorted(methods.items()))
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path
