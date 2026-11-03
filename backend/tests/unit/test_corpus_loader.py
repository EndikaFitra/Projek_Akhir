"""Tests for `rag.corpus.loader`."""

import hashlib
from pathlib import Path

import pytest

from rag.corpus.loader import load_documents, read_source


def test_load_documents_sorted_with_raw_sha(tmp_path: Path) -> None:
    docs_dir = tmp_path / "data" / "documents"
    docs_dir.mkdir(parents=True)
    (docs_dir / "b_doc-2.md").write_text("# B\n", encoding="utf-8")
    (docs_dir / "a-doc.md").write_text("# A\nisi\n", encoding="utf-8")
    (docs_dir / "notes.txt").write_text("ignored", encoding="utf-8")

    docs = load_documents(docs_dir, tmp_path)

    assert [d.stem for d in docs] == ["a-doc", "b_doc-2"]
    assert docs[0].source_file == "data/documents/a-doc.md"
    assert docs[0].raw == "# A\nisi\n"
    assert docs[0].sha256 == hashlib.sha256(b"# A\nisi\n").hexdigest()
    assert docs[0].replacements == 0


def test_invalid_utf8_is_replaced_and_counted(tmp_path: Path) -> None:
    path = tmp_path / "bad.md"
    data = b"ok \xff\xfe end \xef\xbf\xbd"  # two invalid bytes + one literal U+FFFD
    path.write_bytes(data)

    doc = read_source(path, tmp_path)

    assert doc.replacements == 2
    assert doc.sha256 == hashlib.sha256(data).hexdigest()
    assert doc.source_file == "bad.md"


def test_source_outside_repo_root_is_absolute(tmp_path: Path) -> None:
    path = tmp_path / "x.md"
    path.write_text("x", encoding="utf-8")
    doc = read_source(path, tmp_path / "elsewhere")
    assert doc.source_file == path.resolve().as_posix()


def test_missing_directory_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_documents(tmp_path / "nope")
