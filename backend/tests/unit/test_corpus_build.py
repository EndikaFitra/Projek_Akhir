"""End-to-end tests for `rag.corpus.build` on a small synthetic corpus."""

import hashlib
import json
from pathlib import Path

import pytest

from rag.config import RAGConfig
from rag.corpus import normalizer
from rag.corpus.build import build_corpus
from rag.corpus.types import CorpusDocument, NormalizationStats, NormalizedText

BODY = " ".join(f"kata{i}" for i in range(200))

SOURCES = {
    "peraturan-akademik-2024": f"# Peraturan\n\n## Pasal 1\n\n{BODY}\n",
    "peraturan-akademik-2024_salinan": f"# Peraturan\n\n## Pasal 1\n\n{BODY}\n",
    "kalender_akademik": "# Kalender\n\nJadwal semester ganjil.\n",
    "rusak": "# RUSAK\n\nisi yang memicu error\n",
}


def fake_normalize(raw: str) -> NormalizedText:
    """Deterministic stand-in for the real normalizer."""
    if "RUSAK" in raw:
        raise RuntimeError("normalisasi gagal")
    pasal = ("1",) if "Pasal" in raw else ()
    first = raw.splitlines()[0].lstrip("# ").strip()
    return NormalizedText(
        markdown=raw.strip() + "\n",
        first_heading=first,
        stats=NormalizationStats(
            bab_count=0,
            pasal_numbers=pasal,
            inferred_pasal=pasal,
            pasal_gaps=("1->3",) if pasal else (),
        ),
    )


def make_corpus(root: Path) -> RAGConfig:
    """Create a 4-document corpus under `root` and return a matching config."""
    docs = root / "data" / "documents"
    docs.mkdir(parents=True)
    for stem, text in SOURCES.items():
        (docs / f"{stem}.md").write_text(text, encoding="utf-8")
    manifest = [
        {
            "title": "Peraturan Akademik 2024",
            "download_url": "https://example.test/pa-2024.pdf",
            "relative_path": "Peraturan/peraturan-akademik-2024.pdf",
        }
    ]
    (root / "data" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    by_type = root / "data" / "documents_by_type"
    (by_type / "04_Peraturan Direktur & Peraturan Internal").mkdir(parents=True)
    (by_type / "04_Peraturan Direktur & Peraturan Internal" / "peraturan-akademik-2024.pdf").touch()
    (by_type / "10_Jadwal & Kalender Akademik" / "Sub").mkdir(parents=True)
    (by_type / "10_Jadwal & Kalender Akademik" / "Sub" / "kalender_akademik.pdf").touch()
    return RAGConfig(
        repo_root=root,
        documents_dir=docs,
        manifest_path=root / "data" / "manifest.json",
        by_type_dir=by_type,
        artifacts_dir=root / "artifacts",
    )


@pytest.fixture
def patched_normalizer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(normalizer, "normalize_markdown", fake_normalize)


@pytest.mark.usefixtures("patched_normalizer")
def test_build_end_to_end(tmp_path: Path) -> None:
    config = make_corpus(tmp_path)
    result = build_corpus(config)

    out = tmp_path / "artifacts" / "corpus"
    assert result.out_dir == out
    assert {p.name for p in out.iterdir()} == {"documents.jsonl", "manifest.json", "report.md"}

    lines = (out / "documents.jsonl").read_text(encoding="utf-8").splitlines()
    docs = [CorpusDocument.model_validate_json(line) for line in lines]
    assert [d.doc_id for d in docs] == [
        "kalender-akademik",
        "peraturan-akademik-2024",
        "peraturan-akademik-2024-salinan",
    ]
    by_id = {d.doc_id: d for d in docs}

    pa = by_id["peraturan-akademik-2024"]
    assert pa.title == "Peraturan Akademik 2024"
    assert pa.category == "04_Peraturan Direktur & Peraturan Internal"
    assert pa.year == 2024
    assert pa.source_url == "https://example.test/pa-2024.pdf"
    assert pa.source_file == "data/documents/peraturan-akademik-2024.md"
    raw = (config.documents_dir / "peraturan-akademik-2024.md").read_bytes()
    assert pa.sha256 == hashlib.sha256(raw).hexdigest()
    assert pa.is_regulation is True

    # Identical text → tie on length → smallest doc_id is canonical.
    assert pa.duplicate_of is None
    assert by_id["peraturan-akademik-2024-salinan"].duplicate_of == "peraturan-akademik-2024"

    cal = by_id["kalender-akademik"]
    assert cal.title == "Kalender"  # first_heading fallback
    assert cal.category == "10_Jadwal & Kalender Akademik"  # nested sub-folder
    assert cal.year is None
    assert cal.source_url is None
    assert cal.is_regulation is False

    assert [f.source_file for f in result.failures] == ["data/documents/rusak.md"]
    assert "normalisasi gagal" in result.failures[0].error

    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["n_documents"] == 3
    assert manifest["n_regulation"] == 2
    assert manifest["n_duplicates"] == 1
    assert manifest["n_failed"] == 1
    assert manifest["source_dir"] == "data/documents"
    assert (
        manifest["corpus_digest"]
        == hashlib.sha256((out / "documents.jsonl").read_bytes()).hexdigest()
    )
    stats = {d["doc_id"]: d for d in manifest["documents"]}
    assert stats["peraturan-akademik-2024"]["pasal_count"] == 1
    assert stats["peraturan-akademik-2024"]["inferred_pasal"] == ["1"]
    assert stats["kalender-akademik"]["pasal_gaps"] == []

    report = (out / "report.md").read_text(encoding="utf-8")
    assert result.corpus_digest in report
    assert "rusak.md" in report
    assert "peraturan-akademik-2024-salinan" in report
    assert "1->3" in report
    assert "## Pasal yang Disisipkan" in report


@pytest.mark.usefixtures("patched_normalizer")
def test_digest_deterministic_across_runs(tmp_path: Path) -> None:
    config = make_corpus(tmp_path)
    first = build_corpus(config, tmp_path / "run1")
    second = build_corpus(config, tmp_path / "run2")
    assert first.corpus_digest == second.corpus_digest
    assert (tmp_path / "run1" / "documents.jsonl").read_bytes() == (
        tmp_path / "run2" / "documents.jsonl"
    ).read_bytes()
    assert "created_at" not in (tmp_path / "run1" / "documents.jsonl").read_text(encoding="utf-8")
