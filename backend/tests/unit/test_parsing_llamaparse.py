"""Unit tests for rag.parsing.llamaparse (fully mocked, no network)."""

import asyncio
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from rag.parsing import llamaparse
from rag.parsing.llamaparse import LlamaParseError, parse_pdf, parse_pdf_normalized

RAW_PAGES = [
    "# PERATURAN DIREKTUR\n\n## BAB I\n\n## KETENTUAN UMUM\n\n## Pasal 1\n\nIsi pasal satu.",
    "## Pasal 2\n\n## Penyelenggaraan Program Pendidikan\n\nIsi pasal dua.",
]


@dataclass
class FakeDoc:
    text: str


class FakeParser:
    """Parser double: fails ``failures`` times, then returns ``docs``."""

    def __init__(self, docs: list[FakeDoc], failures: int = 0) -> None:
        self.docs = docs
        self.failures = failures
        self.calls: list[str] = []

    async def aload_data(self, file_path: str) -> list[FakeDoc]:
        self.calls.append(file_path)
        if len(self.calls) <= self.failures:
            raise ConnectionError(f"boom {len(self.calls)}")
        return self.docs


class HangingParser:
    """Parser double that never completes."""

    def __init__(self) -> None:
        self.calls = 0

    async def aload_data(self, file_path: str) -> list[FakeDoc]:
        self.calls += 1
        await asyncio.Event().wait()
        return []


@pytest.fixture
def pdf(tmp_path: Path) -> Path:
    path = tmp_path / "peraturan.pdf"
    path.write_bytes(b"%PDF-1.4 fake")
    return path


@pytest.fixture
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    recorded: list[float] = []

    async def fake_sleep(delay: float, *args: Any, **kwargs: Any) -> None:
        recorded.append(delay)

    monkeypatch.setattr(llamaparse.asyncio, "sleep", fake_sleep)
    return recorded


@pytest.fixture(autouse=True)
def _no_env_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLAMA_CLOUD_API_KEY", raising=False)


def _factory(parser: Any, seen_keys: list[str] | None = None) -> Any:
    def build(key: str) -> Any:
        if seen_keys is not None:
            seen_keys.append(key)
        return parser

    return build


async def test_success_joins_documents_and_normalizes(pdf: Path, sleeps: list[float]) -> None:
    parser = FakeParser([FakeDoc(t) for t in RAW_PAGES])
    keys: list[str] = []

    raw = await parse_pdf(pdf, api_key="k-explicit", parser_factory=_factory(parser, keys))
    assert raw == "\n\n".join(RAW_PAGES)
    assert parser.calls == [str(pdf)]
    assert keys == ["k-explicit"]
    assert sleeps == []

    normalized = await parse_pdf_normalized(pdf, api_key="k", parser_factory=_factory(parser))
    assert "#### Pasal 2 Penyelenggaraan Program Pendidikan" in normalized.markdown
    assert "# BAB I KETENTUAN UMUM" in normalized.markdown


async def test_api_key_from_env(
    pdf: Path, sleeps: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLAMA_CLOUD_API_KEY", "k-env")
    keys: list[str] = []
    await parse_pdf(pdf, parser_factory=_factory(FakeParser([FakeDoc("teks")]), keys))
    assert keys == ["k-env"]


async def test_retry_then_success(pdf: Path, sleeps: list[float]) -> None:
    parser = FakeParser([FakeDoc("halo")], failures=2)
    text = await parse_pdf(
        pdf, api_key="k", max_retries=3, backoff_s=0.5, parser_factory=_factory(parser)
    )
    assert text == "halo"
    assert len(parser.calls) == 3
    assert sleeps == [0.5, 1.0]


async def test_retries_exhausted_raises_with_attempt_count(pdf: Path, sleeps: list[float]) -> None:
    parser = FakeParser([FakeDoc("never")], failures=10)
    with pytest.raises(LlamaParseError, match="3 percobaan") as excinfo:
        await parse_pdf(pdf, api_key="k", max_retries=3, parser_factory=_factory(parser))
    assert len(parser.calls) == 3
    assert sleeps == [2.0, 4.0]
    assert isinstance(excinfo.value.__cause__, ConnectionError)


async def test_timeout_is_retried_then_raises(pdf: Path) -> None:
    parser = HangingParser()
    with pytest.raises(LlamaParseError, match="2 percobaan") as excinfo:
        await parse_pdf(
            pdf,
            api_key="k",
            timeout_s=0.01,
            max_retries=2,
            backoff_s=0.0,
            parser_factory=_factory(parser),
        )
    assert parser.calls == 2
    assert isinstance(excinfo.value.__cause__, TimeoutError)


async def test_missing_key_raises(pdf: Path) -> None:
    parser = FakeParser([FakeDoc("x")])
    with pytest.raises(LlamaParseError, match="LLAMA_CLOUD_API_KEY belum di-set"):
        await parse_pdf(pdf, parser_factory=_factory(parser))
    with pytest.raises(LlamaParseError, match="LLAMA_CLOUD_API_KEY belum di-set"):
        await parse_pdf(pdf, api_key="", parser_factory=_factory(parser))
    assert parser.calls == []


async def test_missing_file_raises_without_retry(tmp_path: Path, sleeps: list[float]) -> None:
    parser = FakeParser([FakeDoc("x")])
    with pytest.raises(LlamaParseError, match="tidak ditemukan"):
        await parse_pdf(tmp_path / "nope.pdf", api_key="k", parser_factory=_factory(parser))
    assert parser.calls == []
    assert sleeps == []


async def test_non_pdf_suffix_raises(tmp_path: Path, sleeps: list[float]) -> None:
    path = tmp_path / "doc.md"
    path.write_text("# x", encoding="utf-8")
    parser = FakeParser([FakeDoc("x")])
    with pytest.raises(LlamaParseError, match="Bukan file PDF"):
        await parse_pdf(path, api_key="k", parser_factory=_factory(parser))
    assert parser.calls == []


@pytest.mark.parametrize("docs", [[], [FakeDoc("")], [FakeDoc("  \n "), FakeDoc("")]])
async def test_empty_result_raises(pdf: Path, sleeps: list[float], docs: list[FakeDoc]) -> None:
    with pytest.raises(LlamaParseError, match="kosong"):
        await parse_pdf(pdf, api_key="k", parser_factory=_factory(FakeParser(docs)))


def test_module_import_is_lazy_and_warning_free() -> None:
    code = (
        "import sys, warnings\n"
        "warnings.simplefilter('error')\n"
        "import rag.parsing.llamaparse\n"
        "assert 'llama_cloud_services' not in sys.modules\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parents[2],
        check=False,
    )
    assert result.returncode == 0, result.stderr
