"""Tests for rag.chunking.pipeline and the `chunk` CLI subcommand (TASK-05)."""

import json
from pathlib import Path

import pytest

from rag.chunking import pipeline
from rag.chunking.recursive import RecursiveChunker
from rag.cli import main
from rag.config import RAGConfig
from rag.corpus.types import CorpusDocument


def _doc(doc_id: str, markdown: str, duplicate_of: str | None = None) -> CorpusDocument:
    return CorpusDocument(
        doc_id=doc_id,
        title=f"Judul {doc_id}",
        category="04_Peraturan",
        year=2024,
        source_file=f"data/documents/{doc_id}.md",
        source_url=None,
        sha256="0" * 64,
        is_regulation=True,
        duplicate_of=duplicate_of,
        markdown=markdown,
    )


def _regulation(n: int) -> str:
    parts = ["# BAB I UMUM", ""]
    for p in range(1, n + 1):
        parts += [f"#### Pasal {p} Judul", "", f"(1) Mahasiswa wajib {'kata ' * 60}.", ""]
    return "\n".join(parts)


def _write_corpus(corpus_dir: Path) -> None:
    corpus_dir.mkdir(parents=True)
    docs = [
        _doc("b-doc", _regulation(3)),
        _doc("a-doc", _regulation(2)),
        _doc("c-dup", "x", "a-doc"),
    ]
    lines = [d.model_dump_json() for d in docs]
    (corpus_dir / "documents.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (corpus_dir / "manifest.json").write_text(json.dumps({"corpus_digest": "abc"}), "utf-8")


def test_load_corpus_skips_duplicates(tmp_path: Path) -> None:
    _write_corpus(tmp_path / "corpus")
    assert {d.doc_id for d in pipeline.load_corpus(tmp_path / "corpus")} == {"a-doc", "b-doc"}
    all_docs = pipeline.load_corpus(tmp_path / "corpus", include_duplicates=True)
    assert len(all_docs) == 3
    assert pipeline.corpus_digest(tmp_path / "corpus") == "abc"
    with pytest.raises(FileNotFoundError):
        pipeline.load_corpus(tmp_path / "missing")


def test_token_stats() -> None:
    stats = pipeline.token_stats([10, 20, 30, 40], min_tokens=25)
    assert stats["n_chunks"] == 4
    assert stats["tokens_mean"] == 25.0
    assert stats["tokens_median"] == 25.0
    assert stats["tokens_min"] == 10
    assert stats["tokens_max"] == 40
    assert stats["below_min"] == 2
    assert pipeline.token_stats([], 32) == {"n_chunks": 0}


def test_chunk_corpus_writes_sorted_jsonl_and_records_failures(tmp_path: Path) -> None:
    class Boom(RecursiveChunker):
        def split(self, doc: CorpusDocument):  # type: ignore[no-untyped-def]
            if doc.doc_id == "b-doc":
                raise RuntimeError("rusak")
            return super().split(doc)

    config = RAGConfig()
    docs = [_doc("b-doc", _regulation(3)), _doc("a-doc", _regulation(2))]
    result = pipeline.chunk_corpus(docs, Boom(config), tmp_path / "recursive.jsonl", config)
    rows = [
        json.loads(line) for line in (tmp_path / "recursive.jsonl").read_text("utf-8").splitlines()
    ]
    assert rows
    assert {r["doc_id"] for r in rows} == {"a-doc"}
    assert set(rows[0]) == {"chunk_id", "doc_id", "method", "index", "text", "metadata"}
    assert result.failures == [("b-doc", "RuntimeError: rusak")]
    assert result.n_documents == 1
    assert result.stats["n_chunks"] == len(rows)
    assert not (tmp_path / "recursive.jsonl.tmp").exists()


def test_chunk_corpus_deterministic(tmp_path: Path) -> None:
    config = RAGConfig()
    docs = [_doc("a-doc", _regulation(4))]
    r1 = pipeline.chunk_corpus(docs, RecursiveChunker(config), tmp_path / "1.jsonl", config)
    r2 = pipeline.chunk_corpus(docs, RecursiveChunker(config), tmp_path / "2.jsonl", config)
    assert r1.sha256 == r2.sha256
    assert (tmp_path / "1.jsonl").read_bytes() == (tmp_path / "2.jsonl").read_bytes()


def test_cli_chunk_writes_outputs_and_merges_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    corpus, out = tmp_path / "corpus", tmp_path / "chunks"
    _write_corpus(corpus)
    base = ["chunk", "--corpus", str(corpus), "--out", str(out)]

    assert main([*base, "--method", "recursive"]) == 0
    assert main([*base, "--method", "hierarchical"]) == 0

    manifest = json.loads((out / "manifest.json").read_text("utf-8"))
    assert set(manifest["methods"]) == {"recursive", "hierarchical"}
    for method in ("recursive", "hierarchical"):
        entry = manifest["methods"][method]
        assert (out / f"{method}.jsonl").is_file()
        assert entry["n_documents"] == 2
        assert entry["n_chunks"] > 0
        assert entry["corpus_digest"] == "abc"
        assert entry["tokens_max"] <= 512
    assert manifest["params"]["chunk_size"] == 512
    assert "hierarchical" in capsys.readouterr().out
