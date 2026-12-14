"""Corpus build: load → normalize → metadata → dedup → `artifacts/corpus/*`.

Outputs (in `out_dir`, default `<artifacts>/corpus`):

* `documents.jsonl` — one `CorpusDocument` per line, sorted by `doc_id`; byte-identical
  across runs on the same input (no timestamps inside).
* `manifest.json` — `corpus_digest` (SHA-256 of `documents.jsonl`), counts, `created_at`
  and per-document structural stats.
* `report.md` — QA report in Bahasa Indonesia (see `rag.corpus.report`).
"""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from rag.config import RAGConfig
from rag.corpus import normalizer
from rag.corpus.dedup import DedupResult, find_duplicates
from rag.corpus.loader import SourceDocument, list_sources, read_source, relative_posix
from rag.corpus.metadata import (
    assign_doc_ids,
    choose_title,
    extract_year,
    load_category_index,
    load_manifest_index,
)
from rag.corpus.report import render_report
from rag.corpus.types import CorpusDocument, NormalizationStats

DOCUMENTS_FILE = "documents.jsonl"
MANIFEST_FILE = "manifest.json"
REPORT_FILE = "report.md"


@dataclass(frozen=True)
class DocumentRecord:
    """Per-document build facts used by the manifest and the QA report."""

    doc_id: str
    stem: str
    category: str | None
    stats: NormalizationStats
    in_manifest: bool
    replacements: int


@dataclass(frozen=True)
class BuildFailure:
    """A source file that could not be processed."""

    source_file: str
    error: str


@dataclass
class BuildResult:
    """Everything produced by `build_corpus()`."""

    documents: list[CorpusDocument]
    records: list[DocumentRecord]
    failures: list[BuildFailure]
    dedup: DedupResult
    warnings: list[str]
    corpus_digest: str
    created_at: str
    source_dir: str
    n_source_files: int
    out_dir: Path
    output_paths: dict[str, Path] = field(default_factory=dict)

    @property
    def n_regulation(self) -> int:
        """Number of documents with at least one Pasal."""
        return sum(1 for d in self.documents if d.is_regulation)

    @property
    def n_duplicates(self) -> int:
        """Number of documents marked `duplicate_of` another one."""
        return sum(1 for d in self.documents if d.duplicate_of is not None)


def _error_text(exc: BaseException) -> str:
    message = str(exc).strip()
    return f"{type(exc).__name__}: {message}" if message else type(exc).__name__


def serialize_documents(documents: list[CorpusDocument]) -> bytes:
    """Serialize documents to JSONL bytes (deterministic, UTF-8, `ensure_ascii=False`)."""
    lines = [json.dumps(doc.model_dump(mode="json"), ensure_ascii=False) for doc in documents]
    return "".join(f"{line}\n" for line in lines).encode("utf-8")


def _manifest_payload(result: BuildResult) -> dict[str, object]:
    return {
        "corpus_digest": result.corpus_digest,
        "n_documents": len(result.documents),
        "n_regulation": result.n_regulation,
        "n_duplicates": result.n_duplicates,
        "n_failed": len(result.failures),
        "n_source_files": result.n_source_files,
        "created_at": result.created_at,
        "source_dir": result.source_dir,
        "documents": [
            {
                "doc_id": r.doc_id,
                "bab_count": r.stats.bab_count,
                "pasal_count": len(r.stats.pasal_numbers),
                "inferred_pasal": list(r.stats.inferred_pasal),
                "pasal_gaps": list(r.stats.pasal_gaps),
                "tables_converted": r.stats.tables_converted,
                "headings_demoted": r.stats.headings_demoted,
                "has_preamble": r.stats.has_preamble,
            }
            for r in result.records
        ],
        "failures": [{"source_file": f.source_file, "error": f.error} for f in result.failures],
    }


def build_corpus(config: RAGConfig, out_dir: Path | None = None) -> BuildResult:
    """Build the normalized corpus and write its artifacts.

    Per-document errors (read or normalization) are recorded as failures; the build
    continues with the remaining documents.

    Args:
        config: Source paths and artifacts root.
        out_dir: Output directory (default `config.corpus_dir`).

    Returns:
        The build result including output paths.

    Raises:
        FileNotFoundError: If the documents directory or manifest is missing.
        DocIdCollisionError: If two stems map to the same `doc_id`.
    """
    target = out_dir if out_dir is not None else config.corpus_dir
    manifest_index = load_manifest_index(config.manifest_path)
    category_index = load_category_index(config.by_type_dir)
    warnings = list(category_index.warnings)
    failures: list[BuildFailure] = []

    paths = list_sources(config.documents_dir)
    doc_ids = assign_doc_ids(p.stem for p in paths)

    sources: list[SourceDocument] = []
    for path in paths:
        try:
            sources.append(read_source(path, config.repo_root))
        except Exception as exc:
            failures.append(BuildFailure(relative_posix(path, config.repo_root), _error_text(exc)))

    drafts: dict[str, tuple[SourceDocument, str, NormalizationStats]] = {}
    records: dict[str, DocumentRecord] = {}
    meta: dict[str, tuple[str, str | None, int | None, str | None]] = {}
    for src in sources:
        doc_id = doc_ids[src.stem]
        try:
            normalized = normalizer.normalize_markdown(src.raw)
            entry = manifest_index.get(src.stem)
            manifest_title = entry.title if entry else None
            title = choose_title(manifest_title, normalized.first_heading, src.stem)
            year = extract_year(src.stem, title)
            category = category_index.by_stem.get(src.stem)
        except Exception as exc:
            failures.append(BuildFailure(src.source_file, _error_text(exc)))
            continue
        drafts[doc_id] = (src, normalized.markdown, normalized.stats)
        meta[doc_id] = (title, category, year, entry.download_url if entry else None)
        records[doc_id] = DocumentRecord(
            doc_id=doc_id,
            stem=src.stem,
            category=category,
            stats=normalized.stats,
            in_manifest=entry is not None,
            replacements=src.replacements,
        )
        if entry is None:
            warnings.append(f"{src.source_file}: tidak ada entri di manifest")
        if category is None:
            warnings.append(f"{src.source_file}: kategori tidak ditemukan di documents_by_type")

    dedup = find_duplicates(
        {doc_id: d[1] for doc_id, d in drafts.items()},
        years={doc_id: m[2] for doc_id, m in meta.items()},
    )

    documents: list[CorpusDocument] = []
    for doc_id in sorted(drafts):
        src, markdown, stats = drafts[doc_id]
        title, category, year, url = meta[doc_id]
        documents.append(
            CorpusDocument(
                doc_id=doc_id,
                title=title,
                category=category,
                year=year,
                source_file=src.source_file,
                source_url=url,
                sha256=src.sha256,
                is_regulation=len(stats.pasal_numbers) >= 1,
                duplicate_of=dedup.duplicate_of.get(doc_id),
                markdown=markdown,
            )
        )

    payload = serialize_documents(documents)
    result = BuildResult(
        documents=documents,
        records=[records[d.doc_id] for d in documents],
        failures=sorted(failures, key=lambda f: f.source_file),
        dedup=dedup,
        warnings=warnings,
        corpus_digest=hashlib.sha256(payload).hexdigest(),
        created_at=datetime.now(UTC).isoformat(timespec="seconds"),
        source_dir=relative_posix(config.documents_dir, config.repo_root),
        n_source_files=len(paths),
        out_dir=target,
    )

    target.mkdir(parents=True, exist_ok=True)
    documents_path = target / DOCUMENTS_FILE
    manifest_path = target / MANIFEST_FILE
    report_path = target / REPORT_FILE
    documents_path.write_bytes(payload)
    manifest_path.write_text(
        json.dumps(_manifest_payload(result), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report_path.write_text(render_report(result), encoding="utf-8")
    result.output_paths = {
        "documents": documents_path,
        "manifest": manifest_path,
        "report": report_path,
    }
    return result
