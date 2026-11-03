"""PDF → markdown parsing via LlamaParse, followed by corpus-identical normalization.

The LlamaParse client (``llama-cloud-services``) is imported lazily inside the default
parser factory because the package emits a ``DeprecationWarning`` on import; importing this
module therefore stays warning-free and network-free.
"""

from __future__ import annotations

import asyncio
import logging
import os
import warnings
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from rag.corpus.normalizer import normalize_markdown
from rag.corpus.types import NormalizedText

logger = logging.getLogger(__name__)

API_KEY_ENV = "LLAMA_CLOUD_API_KEY"


class LlamaParseError(RuntimeError):
    """Raised when a PDF cannot be parsed into markdown via LlamaParse."""


def _default_parser_factory(api_key: str) -> Any:
    """Build a LlamaParse client configured for Indonesian markdown output.

    Args:
        api_key: LlamaCloud API key.

    Returns:
        A ``llama_cloud_services.LlamaParse`` instance.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        from llama_cloud_services import LlamaParse

    return LlamaParse(api_key=api_key, result_type="markdown", language="id", verbose=False)


def _resolve_api_key(api_key: str | None) -> str:
    """Return the explicit API key or fall back to the environment.

    Args:
        api_key: Explicit key; ``None`` or empty means "use the environment".

    Returns:
        The non-empty API key.

    Raises:
        LlamaParseError: If no key is available.
    """
    key = (api_key or os.environ.get(API_KEY_ENV, "")).strip()
    if not key:
        raise LlamaParseError(f"{API_KEY_ENV} belum di-set")
    return key


def _validate_path(path: Path) -> None:
    """Ensure ``path`` is an existing ``.pdf`` file.

    Args:
        path: Candidate PDF path.

    Raises:
        LlamaParseError: If the file is missing or not a PDF.
    """
    if path.suffix.lower() != ".pdf":
        raise LlamaParseError(f"Bukan file PDF: {path}")
    if not path.is_file():
        raise LlamaParseError(f"File tidak ditemukan: {path}")


def _join_documents(documents: Iterable[Any]) -> str:
    """Join the ``text`` attribute of LlamaParse documents.

    Args:
        documents: Documents returned by ``aload_data``.

    Returns:
        Non-empty page texts joined with blank lines.
    """
    texts = [str(getattr(doc, "text", "") or "") for doc in documents]
    return "\n\n".join(text for text in texts if text.strip())


async def parse_pdf(
    path: Path,
    *,
    api_key: str | None = None,
    timeout_s: float = 300,
    max_retries: int = 3,
    backoff_s: float = 2.0,
    parser_factory: Callable[[str], Any] | None = None,
) -> str:
    """Parse a PDF into raw markdown using LlamaParse.

    Each attempt is bounded by ``timeout_s``. Any exception (including timeouts) triggers a
    retry after ``backoff_s * 2**attempt`` seconds, up to ``max_retries`` attempts in total.

    Args:
        path: Path to the ``.pdf`` file.
        api_key: LlamaCloud API key; defaults to env ``LLAMA_CLOUD_API_KEY``.
        timeout_s: Per-attempt timeout in seconds.
        max_retries: Maximum number of attempts in total (values < 1 are treated as 1).
        backoff_s: Base delay for exponential backoff between attempts.
        parser_factory: Builds a parser exposing ``async aload_data(str)`` from the API
            key; defaults to a markdown/Indonesian ``LlamaParse`` client.

    Returns:
        Markdown text of all returned documents joined with ``"\\n\\n"``.

    Raises:
        LlamaParseError: If the key is missing, the file is missing / not a PDF, all
            attempts fail, or the parsed text is empty.
    """
    path = Path(path)
    _validate_path(path)
    key = _resolve_api_key(api_key)
    factory = parser_factory or _default_parser_factory
    parser = factory(key)

    attempts = max(1, max_retries)
    last_error: BaseException | None = None
    documents: Any = None
    for attempt in range(attempts):
        try:
            documents = await asyncio.wait_for(parser.aload_data(str(path)), timeout_s)
            break
        except Exception as exc:
            last_error = exc
            logger.warning(
                "LlamaParse attempt %d/%d failed for %s: %r", attempt + 1, attempts, path, exc
            )
            if attempt + 1 < attempts:
                await asyncio.sleep(backoff_s * 2**attempt)
    else:
        raise LlamaParseError(
            f"LlamaParse gagal setelah {attempts} percobaan untuk {path}: {last_error!r}"
        ) from last_error

    text = _join_documents(documents or [])
    if not text.strip():
        raise LlamaParseError(f"LlamaParse mengembalikan teks kosong untuk {path}")
    return text


async def parse_pdf_normalized(path: Path, **kwargs: Any) -> NormalizedText:
    """Parse a PDF via LlamaParse and apply the corpus normalization.

    Args:
        path: Path to the ``.pdf`` file.
        **kwargs: Forwarded to :func:`parse_pdf`.

    Returns:
        The normalized document, identical in shape to normalized corpus markdown.

    Raises:
        LlamaParseError: Propagated from :func:`parse_pdf`.
    """
    return normalize_markdown(await parse_pdf(path, **kwargs))
