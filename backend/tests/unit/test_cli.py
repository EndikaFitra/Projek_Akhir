"""Tests for `rag.cli`."""

from pathlib import Path

import pytest

from rag.cli import build_parser, main
from rag.config import BACKEND_DIR, REPO_ROOT, RAGConfig
from rag.corpus import normalizer
from tests.unit.test_corpus_build import fake_normalize, make_corpus


def _argv(config_root: Path, out: Path) -> list[str]:
    data = config_root / "data"
    return [
        "normalize",
        "--source",
        str(data / "documents"),
        "--manifest",
        str(data / "manifest.json"),
        "--by-type",
        str(data / "documents_by_type"),
        "--out",
        str(out),
    ]


def test_normalize_writes_outputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    config = make_corpus(tmp_path)
    (config.documents_dir / "rusak.md").unlink()
    monkeypatch.setattr(normalizer, "normalize_markdown", fake_normalize)
    out = tmp_path / "out"

    code = main(_argv(tmp_path, out))

    assert code == 0
    for name in ("documents.jsonl", "manifest.json", "report.md"):
        assert (out / name).is_file()
    printed = capsys.readouterr().out
    assert "corpus_digest" in printed
    assert "Duplikat         : 1" in printed


def test_normalize_exit_code_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    make_corpus(tmp_path)
    monkeypatch.setattr(normalizer, "normalize_markdown", fake_normalize)

    code = main(_argv(tmp_path, tmp_path / "out"))

    assert code == 1
    assert "rusak.md" in capsys.readouterr().err


def test_default_out_uses_artifacts_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    make_corpus(tmp_path)
    monkeypatch.setattr(normalizer, "normalize_markdown", fake_normalize)
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path / "arts"))
    argv = _argv(tmp_path, tmp_path)[:-2]  # drop --out

    main(argv)

    assert (tmp_path / "arts" / "corpus" / "documents.jsonl").is_file()


def test_subcommand_required() -> None:
    with pytest.raises(SystemExit):
        build_parser().parse_args([])


def test_rag_config_artifacts_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ARTIFACTS_DIR", raising=False)
    assert RAGConfig().artifacts_dir == REPO_ROOT / "artifacts"
    assert RAGConfig().documents_dir == REPO_ROOT / "data" / "documents"
    monkeypatch.setenv("ARTIFACTS_DIR", "../custom")
    assert RAGConfig().artifacts_dir == (BACKEND_DIR / "../custom").resolve()
    assert RAGConfig().corpus_dir == (BACKEND_DIR / "../custom").resolve() / "corpus"
