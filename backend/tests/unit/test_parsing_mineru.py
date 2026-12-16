"""Unit tests for rag.parsing.mineru (uses httpx.MockTransport, no network)."""

from __future__ import annotations

import asyncio
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import httpx
import pytest

from rag.parsing import mineru
from rag.parsing.mineru import MinerUParseError, parse_pdf, parse_pdf_normalized

RAW_MARKDOWN = (
    "# PERATURAN DIREKTUR\n\n"
    "## BAB I\n\n"
    "## KETENTUAN UMUM\n\n"
    "## Pasal 1\n\n"
    "Isi pasal satu.\n\n"
    "## Pasal 2\n\n"
    "## Penyelenggaraan Program Pendidikan\n\n"
    "Isi pasal dua."
)


def _make_zip(files: dict[str, str | bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buf.getvalue()


@pytest.fixture
def pdf(tmp_path: Path) -> Path:
    path = tmp_path / "peraturan.pdf"
    path.write_bytes(b"%PDF-1.4 fake-pdf-bytes")
    return path


@pytest.fixture
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    recorded: list[float] = []

    async def fake_sleep(delay: float, *args: Any, **kwargs: Any) -> None:
        recorded.append(delay)

    monkeypatch.setattr(mineru.asyncio, "sleep", fake_sleep)
    return recorded


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MINERU_API_KEY", raising=False)
    monkeypatch.delenv("MINERU_API_BASE_URL", raising=False)


def _client_factory(handler: Any) -> Any:
    def build() -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(handler))

    return build


async def test_full_batch_flow_uploads_polls_unzips_and_normalizes(
    pdf: Path, sleeps: list[float]
) -> None:
    seen: dict[str, Any] = {"polls": 0}
    zip_bytes = _make_zip(
        {
            "images/page_1.jpg": b"\xff\xd8\xff",
            "full.md": RAW_MARKDOWN,
            "layout.json": "{}",
        }
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if (
            request.method == "POST"
            and str(request.url) == "https://mineru.net/api/v4/file-urls/batch"
        ):
            seen["batch_auth"] = request.headers.get("authorization")
            seen["batch_body"] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "msg": "ok",
                    "data": {
                        "batch_id": "batch-123",
                        "file_urls": ["https://oss.example/upload/peraturan.pdf?sig=abc"],
                    },
                },
            )
        if (
            request.method == "PUT"
            and str(request.url) == "https://oss.example/upload/peraturan.pdf?sig=abc"
        ):
            seen["put_auth"] = request.headers.get("authorization")
            seen["put_body"] = request.content
            return httpx.Response(200)
        if (
            request.method == "GET"
            and str(request.url) == "https://mineru.net/api/v4/extract-results/batch/batch-123"
        ):
            seen["polls"] += 1
            seen["poll_auth"] = request.headers.get("authorization")
            states = ["waiting-file", "running", "done"]
            state = states[min(seen["polls"] - 1, len(states) - 1)]
            item: dict[str, Any] = {"file_name": "peraturan.pdf", "state": state}
            if state == "done":
                item["full_zip_url"] = "https://cdn.example/results/batch-123.zip"
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "msg": "ok",
                    "data": {"batch_id": "batch-123", "extract_result": [item]},
                },
            )
        if (
            request.method == "GET"
            and str(request.url) == "https://cdn.example/results/batch-123.zip"
        ):
            seen["zip_auth"] = request.headers.get("authorization")
            return httpx.Response(200, content=zip_bytes)
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    raw = await parse_pdf(
        pdf,
        api_key="tok-explicit",
        model_version="vlm",
        language="auto",
        poll_interval_s=1.5,
        client_factory=_client_factory(handler),
    )

    assert raw == RAW_MARKDOWN
    assert seen["batch_auth"] == "Bearer tok-explicit"
    assert seen["batch_body"]["model_version"] == "vlm"
    assert seen["batch_body"]["language"] == "auto"
    assert seen["batch_body"]["enable_table"] is True
    assert seen["batch_body"]["enable_formula"] is True
    assert seen["batch_body"]["files"][0]["name"] == "peraturan.pdf"
    assert seen["put_auth"] is None
    assert seen["put_body"] == b"%PDF-1.4 fake-pdf-bytes"
    assert seen["poll_auth"] == "Bearer tok-explicit"
    assert seen["polls"] == 3
    assert seen["zip_auth"] is None
    assert sleeps == [1.5, 1.5]

    seen["polls"] = 0
    normalized = await parse_pdf_normalized(
        pdf, api_key="tok-explicit", client_factory=_client_factory(handler)
    )
    assert "#### Pasal 2 Penyelenggaraan Program Pendidikan" in normalized.markdown
    assert "# BAB I KETENTUAN UMUM" in normalized.markdown


async def test_api_key_and_base_url_from_env(
    pdf: Path, sleeps: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MINERU_API_KEY", "tok-env")
    monkeypatch.setenv("MINERU_API_BASE_URL", "https://custom.mineru.example/api/v4/")
    zip_bytes = _make_zip({"nested/markdown.md": "# Judul\n\nIsi dokumen."})
    seen_urls: list[str] = []
    seen_auth: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        seen_auth.append(request.headers.get("authorization"))
        if request.url.path.endswith("/file-urls/batch"):
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {"batch_id": "b1", "file_urls": ["https://oss.example/u1"]},
                },
            )
        if request.method == "PUT":
            return httpx.Response(200)
        if request.url.path.endswith("/extract-results/batch/b1"):
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "extract_result": [
                            {"state": "done", "full_zip_url": "https://cdn.example/r1.zip"}
                        ]
                    },
                },
            )
        return httpx.Response(200, content=zip_bytes)

    text = await parse_pdf(pdf, client_factory=_client_factory(handler))
    assert text == "# Judul\n\nIsi dokumen."
    assert seen_urls[0] == "https://custom.mineru.example/api/v4/file-urls/batch"
    assert seen_auth[0] == "Bearer tok-env"


async def test_retries_transient_server_error_then_succeeds(pdf: Path, sleeps: list[float]) -> None:
    attempts = 0
    zip_bytes = _make_zip({"full.md": "halo mineru"})

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        if request.url.path.endswith("/file-urls/batch"):
            attempts += 1
            if attempts <= 2:
                return httpx.Response(503, text="overloaded")
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {"batch_id": "b-ok", "file_urls": ["https://oss.example/u"]},
                },
            )
        if request.method == "PUT":
            return httpx.Response(200)
        if request.url.path.endswith("/extract-results/batch/b-ok"):
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "extract_result": [
                            {"state": "done", "full_zip_url": "https://cdn.example/ok.zip"}
                        ]
                    },
                },
            )
        return httpx.Response(200, content=zip_bytes)

    text = await parse_pdf(
        pdf,
        api_key="tok",
        max_retries=3,
        backoff_s=0.5,
        client_factory=_client_factory(handler),
    )
    assert text == "halo mineru"
    assert attempts == 3
    assert sleeps == [0.5, 1.0]


async def test_retries_exhausted_raises_with_attempt_count(pdf: Path, sleeps: list[float]) -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ConnectError("network down")

    with pytest.raises(MinerUParseError, match="3 percobaan") as excinfo:
        await parse_pdf(pdf, api_key="tok", max_retries=3, client_factory=_client_factory(handler))
    assert attempts == 3
    assert sleeps == [2.0, 4.0]
    assert isinstance(excinfo.value.__cause__, httpx.ConnectError)


async def test_auth_error_fails_fast_without_retry(pdf: Path, sleeps: list[float]) -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(401, json={"code": -1, "msg": "invalid token"})

    with pytest.raises(MinerUParseError, match="401"):
        await parse_pdf(pdf, api_key="bad", max_retries=3, client_factory=_client_factory(handler))
    assert attempts == 1
    assert sleeps == []


async def test_failed_task_state_raises_without_retry(pdf: Path, sleeps: list[float]) -> None:
    batch_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal batch_calls
        if request.url.path.endswith("/file-urls/batch"):
            batch_calls += 1
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {"batch_id": "b-fail", "file_urls": ["https://oss.example/u"]},
                },
            )
        if request.method == "PUT":
            return httpx.Response(200)
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "extract_result": [
                        {"state": "failed", "err_msg": "encrypted PDF not supported"}
                    ]
                },
            },
        )

    with pytest.raises(MinerUParseError, match="encrypted PDF not supported"):
        await parse_pdf(pdf, api_key="tok", max_retries=3, client_factory=_client_factory(handler))
    assert batch_calls == 1
    assert sleeps == []


async def test_timeout_is_retried_then_raises(pdf: Path) -> None:
    attempts = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        await asyncio.Event().wait()
        return httpx.Response(200)

    with pytest.raises(MinerUParseError, match="2 percobaan") as excinfo:
        await parse_pdf(
            pdf,
            api_key="tok",
            timeout_s=0.02,
            max_retries=2,
            backoff_s=0.0,
            client_factory=_client_factory(handler),
        )
    assert attempts == 2
    assert isinstance(excinfo.value.__cause__, TimeoutError)


async def test_missing_key_raises_without_http(pdf: Path) -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200)

    with pytest.raises(MinerUParseError, match="MINERU_API_KEY belum di-set"):
        await parse_pdf(pdf, client_factory=_client_factory(handler))
    with pytest.raises(MinerUParseError, match="MINERU_API_KEY belum di-set"):
        await parse_pdf(pdf, api_key="", client_factory=_client_factory(handler))
    assert not called


async def test_missing_file_raises_without_retry(tmp_path: Path, sleeps: list[float]) -> None:
    with pytest.raises(MinerUParseError, match="tidak ditemukan"):
        await parse_pdf(tmp_path / "nope.pdf", api_key="tok")
    assert sleeps == []


async def test_non_pdf_suffix_raises(tmp_path: Path, sleeps: list[float]) -> None:
    path = tmp_path / "doc.md"
    path.write_text("# x", encoding="utf-8")
    with pytest.raises(MinerUParseError, match="Bukan file PDF"):
        await parse_pdf(path, api_key="tok")
    assert sleeps == []


@pytest.mark.parametrize(
    "zip_content,match",
    [
        (_make_zip({"images/a.png": b"123"}), "Markdown"),
        (_make_zip({"full.md": "   \n  "}), "kosong"),
        (b"not-a-zip-file", "ZIP"),
    ],
)
async def test_invalid_or_empty_zip_raises_without_retry(
    pdf: Path, sleeps: list[float], zip_content: bytes, match: str
) -> None:
    batch_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal batch_calls
        if request.url.path.endswith("/file-urls/batch"):
            batch_calls += 1
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {"batch_id": "b1", "file_urls": ["https://oss.example/u"]},
                },
            )
        if request.method == "PUT":
            return httpx.Response(200)
        if request.url.path.endswith("/extract-results/batch/b1"):
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "extract_result": [
                            {"state": "done", "full_zip_url": "https://cdn.example/r.zip"}
                        ]
                    },
                },
            )
        return httpx.Response(200, content=zip_content)

    with pytest.raises(MinerUParseError, match=match):
        await parse_pdf(pdf, api_key="tok", max_retries=3, client_factory=_client_factory(handler))
    assert batch_calls == 1
    assert sleeps == []


async def test_verify_download_ssl_false_uses_separate_download_client(
    pdf: Path, sleeps: list[float], caplog: pytest.LogCaptureFixture
) -> None:
    zip_bytes = _make_zip({"full.md": "# Judul\n\nTeks hasil."})
    seen_verify: list[bool] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/file-urls/batch"):
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {"batch_id": "b-ssl", "file_urls": ["https://oss.example/u"]},
                },
            )
        if request.method == "PUT":
            return httpx.Response(200)
        if request.url.path.endswith("/extract-results/batch/b-ssl"):
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "extract_result": [
                            {"state": "done", "full_zip_url": "https://cdn.example/r.zip"}
                        ]
                    },
                },
            )
        return httpx.Response(200, content=zip_bytes)

    def download_factory(*, verify: bool) -> httpx.AsyncClient:
        seen_verify.append(verify)
        return httpx.AsyncClient(transport=httpx.MockTransport(handler))

    with caplog.at_level("WARNING"):
        text = await parse_pdf(
            pdf,
            api_key="tok",
            verify_download_ssl=False,
            client_factory=_client_factory(handler),
            download_client_factory=download_factory,
        )

    assert text == "# Judul\n\nTeks hasil."
    assert seen_verify == [False]
    assert any("SSL" in rec.message for rec in caplog.records)
