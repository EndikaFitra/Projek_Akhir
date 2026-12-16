"""PDF → markdown parsing via MinerU Cloud API (v4), followed by corpus-identical normalization.

Workflow for local PDF files (MinerU API v4):
1. ``POST {base_url}/file-urls/batch`` — request a batch ID and presigned OSS upload URL.
2. ``PUT {upload_url}`` — upload raw PDF bytes directly (without ``Authorization`` header).
3. ``GET {base_url}/extract-results/batch/{batch_id}`` — poll until ``state == "done"``.
4. ``GET {full_zip_url}`` — download the result archive and extract its Markdown file.
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import uuid
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

import httpx

from rag.corpus.normalizer import normalize_markdown
from rag.corpus.types import NormalizedText

logger = logging.getLogger(__name__)

API_KEY_ENV = "MINERU_API_KEY"
BASE_URL_ENV = "MINERU_API_BASE_URL"
DEFAULT_BASE_URL = "https://mineru.net/api/v4"
DEFAULT_MODEL_VERSION = "vlm"
DEFAULT_LANGUAGE = "auto"

_IN_PROGRESS_STATES = frozenset(
    {"waiting-file", "uploading", "pending", "queued", "running", "processing", "converting"}
)
_DONE_STATES = frozenset({"done", "success"})
_PREFERRED_MD_NAMES = ("full.md", "markdown.md")


class MinerUParseError(RuntimeError):
    """Raised when a PDF cannot be parsed into markdown via MinerU API."""


class _FatalMinerUError(MinerUParseError):
    """Non-retriable failure (invalid key, auth failure, failed extraction, invalid ZIP)."""


class _DownloadClientFactory(Protocol):
    def __call__(self, *, verify: bool) -> httpx.AsyncClient: ...


def _default_client_factory() -> httpx.AsyncClient:
    """Build an async HTTP client for MinerU API requests and presigned uploads."""
    return httpx.AsyncClient(timeout=httpx.Timeout(60.0, read=120.0), follow_redirects=True)


def _default_download_client_factory(*, verify: bool) -> httpx.AsyncClient:
    """Build an async HTTP client for downloading the unauthenticated MinerU result ZIP."""
    return httpx.AsyncClient(
        timeout=httpx.Timeout(60.0, read=120.0), follow_redirects=True, verify=verify
    )


def _resolve_api_key(api_key: str | None) -> str:
    """Return the explicit API key or fall back to ``MINERU_API_KEY``."""
    key = (api_key or os.environ.get(API_KEY_ENV, "")).strip()
    if not key:
        raise MinerUParseError(f"{API_KEY_ENV} belum di-set")
    return key


def _resolve_base_url(base_url: str | None) -> str:
    """Return the explicit API base URL, env ``MINERU_API_BASE_URL``, or the default v4 URL."""
    raw = (base_url or os.environ.get(BASE_URL_ENV, "") or DEFAULT_BASE_URL).strip()
    return raw.rstrip("/")


def _validate_path(path: Path) -> None:
    """Ensure ``path`` is an existing ``.pdf`` file."""
    if path.suffix.lower() != ".pdf":
        raise MinerUParseError(f"Bukan file PDF: {path}")
    if not path.is_file():
        raise MinerUParseError(f"File tidak ditemukan: {path}")


def _check_auth_status(response: httpx.Response, context: str) -> None:
    """Fail fast on 401/403 auth errors; raise HTTPStatusError for other non-2xx codes."""
    if response.status_code in (401, 403):
        raise _FatalMinerUError(
            f"MinerU API menolak autentikasi ({response.status_code}) saat {context}: "
            f"{response.text[:300]}"
        )
    response.raise_for_status()


def _extract_markdown_from_zip(zip_bytes: bytes, path: Path) -> str:
    """Extract the primary Markdown document from a MinerU result ZIP archive."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise _FatalMinerUError(f"Arsip ZIP hasil MinerU tidak valid untuk {path}") from exc

    with archive:
        md_infos = [
            info
            for info in archive.infolist()
            if not info.is_dir()
            and not info.filename.startswith("__MACOSX/")
            and info.filename.lower().endswith(".md")
        ]
        if not md_infos:
            raise _FatalMinerUError(
                f"Arsip ZIP hasil MinerU tidak mengandung file Markdown untuk {path}"
            )

        selected = next(
            (
                info
                for name in _PREFERRED_MD_NAMES
                for info in md_infos
                if Path(info.filename).name.lower() == name
            ),
            max(md_infos, key=lambda info: info.file_size),
        )
        text = archive.read(selected).decode("utf-8", errors="replace")

    if not text.strip():
        raise _FatalMinerUError(f"MinerU mengembalikan teks Markdown kosong untuk {path}")
    return text


async def _run_once(
    client: httpx.AsyncClient,
    *,
    path: Path,
    pdf_bytes: bytes,
    base_url: str,
    api_key: str,
    model_version: str,
    language: str,
    is_ocr: bool,
    enable_table: bool,
    enable_formula: bool,
    poll_interval_s: float,
    verify_download_ssl: bool,
    download_client_factory: _DownloadClientFactory | None,
) -> str:
    """Execute one full upload → poll → download → unzip cycle."""
    auth_headers = {"Authorization": f"Bearer {api_key}"}
    data_id = uuid.uuid4().hex[:16]

    # 1. Request presigned upload URL for a single-file batch
    batch_payload: dict[str, Any] = {
        "files": [{"name": path.name, "is_ocr": is_ocr, "data_id": data_id}],
        "model_version": model_version,
        "language": language,
        "enable_table": enable_table,
        "enable_formula": enable_formula,
    }
    init_resp = await client.post(
        f"{base_url}/file-urls/batch",
        headers={**auth_headers, "Content-Type": "application/json"},
        json=batch_payload,
    )
    _check_auth_status(init_resp, "membuat batch upload")
    init_body = init_resp.json()
    if init_body.get("code") != 0:
        raise MinerUParseError(f"MinerU gagal membuat batch upload: {init_body.get('msg')!r}")

    init_data = init_body.get("data") or {}
    batch_id = str(init_data.get("batch_id") or "").strip()
    file_urls = init_data.get("file_urls") or []
    if not batch_id or not file_urls:
        raise MinerUParseError(f"Respons batch MinerU tidak lengkap: {init_body!r}")
    upload_url = str(file_urls[0])

    # 2. Upload PDF binary directly to presigned OSS URL (must NOT send Authorization header)
    put_resp = await client.put(upload_url, content=pdf_bytes)
    put_resp.raise_for_status()

    # 3. Poll batch extraction results until done or failed
    poll_url = f"{base_url}/extract-results/batch/{batch_id}"
    full_zip_url = ""
    while True:
        poll_resp = await client.get(poll_url, headers=auth_headers)
        _check_auth_status(poll_resp, f"memeriksa status batch {batch_id}")
        poll_body = poll_resp.json()
        if poll_body.get("code") != 0:
            raise MinerUParseError(
                f"MinerU gagal memeriksa status batch {batch_id}: {poll_body.get('msg')!r}"
            )

        results = (poll_body.get("data") or {}).get("extract_result") or []
        if not results:
            await asyncio.sleep(poll_interval_s)
            continue

        item = next((r for r in results if r.get("data_id") == data_id), results[0])
        state = str(item.get("state") or "").lower()

        if state in _DONE_STATES:
            full_zip_url = str(item.get("full_zip_url") or "").strip()
            if not full_zip_url:
                raise MinerUParseError(
                    f"MinerU selesai tanpa full_zip_url untuk batch {batch_id}: {item!r}"
                )
            break
        if state == "failed":
            reason = item.get("err_msg") or item.get("fail_reason") or "tidak diketahui"
            raise _FatalMinerUError(f"MinerU gagal mengekstrak {path.name}: {reason}")
        if state in _IN_PROGRESS_STATES:
            await asyncio.sleep(poll_interval_s)
            continue
        raise _FatalMinerUError(f"Status MinerU tidak dikenal ({state!r}) untuk batch {batch_id}")

    # 4. Download result ZIP (no Authorization header) and extract Markdown
    if not verify_download_ssl:
        logger.warning(
            "Verifikasi SSL dinonaktifkan sementara untuk unduhan ZIP MinerU (%s)",
            full_zip_url.split("?")[0],
        )
        dl_factory = download_client_factory or _default_download_client_factory
        async with dl_factory(verify=False) as dl_client:
            zip_resp = await dl_client.get(full_zip_url)
    elif download_client_factory is not None:
        async with download_client_factory(verify=True) as dl_client:
            zip_resp = await dl_client.get(full_zip_url)
    else:
        zip_resp = await client.get(full_zip_url)
    zip_resp.raise_for_status()
    return _extract_markdown_from_zip(zip_resp.content, path)


async def parse_pdf(
    path: Path,
    *,
    api_key: str | None = None,
    base_url: str | None = None,
    model_version: str = DEFAULT_MODEL_VERSION,
    language: str = DEFAULT_LANGUAGE,
    is_ocr: bool = False,
    enable_table: bool = True,
    enable_formula: bool = True,
    poll_interval_s: float = 3.0,
    timeout_s: float = 300.0,
    max_retries: int = 3,
    backoff_s: float = 2.0,
    verify_download_ssl: bool = True,
    client_factory: Callable[[], httpx.AsyncClient] | None = None,
    download_client_factory: _DownloadClientFactory | None = None,
) -> str:
    """Parse a local PDF into raw markdown using the MinerU Cloud API (v4).

    Each attempt is bounded by ``timeout_s``. Transient failures (network errors, 5xx,
    timeouts) are retried with exponential backoff ``backoff_s * 2**attempt``. Permanent
    errors (invalid input, missing key, 401/403, ``state == "failed"``, invalid/empty ZIP)
    fail immediately without retrying.

    Args:
        path: Path to the ``.pdf`` file.
        api_key: MinerU API token; defaults to env ``MINERU_API_KEY``.
        base_url: MinerU API v4 base URL; defaults to env ``MINERU_API_BASE_URL`` or
            ``https://mineru.net/api/v4``.
        model_version: MinerU extraction backend (``"vlm"`` or ``"pipeline"``).
        language: Document language hint (default ``"auto"``).
        is_ocr: Force OCR on all pages (default ``False``).
        enable_table: Enable table structure recognition (default ``True``).
        enable_formula: Enable formula recognition (default ``True``).
        poll_interval_s: Delay between status polling requests in seconds.
        timeout_s: Per-attempt overall timeout in seconds.
        max_retries: Maximum number of attempts in total (values < 1 are treated as 1).
        backoff_s: Base delay for exponential backoff between failed attempts.
        client_factory: Optional factory returning an ``httpx.AsyncClient`` (for testing).

    Returns:
        Raw Markdown extracted from the MinerU result ZIP archive.

    Raises:
        MinerUParseError: If validation fails, auth fails, extraction fails, or all
            retry attempts are exhausted.
    """
    path = Path(path)
    _validate_path(path)
    key = _resolve_api_key(api_key)
    resolved_base_url = _resolve_base_url(base_url)
    pdf_bytes = path.read_bytes()
    factory = client_factory or _default_client_factory

    attempts = max(1, max_retries)
    last_error: BaseException | None = None
    for attempt in range(attempts):
        try:
            async with factory() as client:
                return await asyncio.wait_for(
                    _run_once(
                        client,
                        path=path,
                        pdf_bytes=pdf_bytes,
                        base_url=resolved_base_url,
                        api_key=key,
                        model_version=model_version,
                        language=language,
                        is_ocr=is_ocr,
                        enable_table=enable_table,
                        enable_formula=enable_formula,
                        poll_interval_s=poll_interval_s,
                        verify_download_ssl=verify_download_ssl,
                        download_client_factory=download_client_factory,
                    ),
                    timeout_s,
                )
        except _FatalMinerUError:
            raise
        except Exception as exc:
            last_error = exc
            logger.warning(
                "MinerU attempt %d/%d failed for %s: %r", attempt + 1, attempts, path, exc
            )
            if attempt + 1 < attempts:
                await asyncio.sleep(backoff_s * 2**attempt)

    raise MinerUParseError(
        f"MinerU gagal setelah {attempts} percobaan untuk {path}: {last_error!r}"
    ) from last_error


async def parse_pdf_normalized(path: Path, **kwargs: Any) -> NormalizedText:
    """Parse a PDF via MinerU Cloud API and apply corpus-identical normalization."""
    return normalize_markdown(await parse_pdf(path, **kwargs))
