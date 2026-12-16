"""ChromaDB HTTP client factory for the web app."""

from functools import lru_cache

import chromadb
from chromadb.api import ClientAPI
from chromadb.config import Settings as ChromaSettings

from app.core.config import get_settings


@lru_cache
def get_chroma_client() -> ClientAPI:
    """Return a cached `chromadb.HttpClient` for `CHROMA_HOST:CHROMA_PORT`.

    Note: the constructor performs network calls (tenant/database validation), so it is
    synchronous and may raise if the server is unreachable; failures are not cached.
    """
    settings = get_settings()
    return chromadb.HttpClient(
        host=settings.CHROMA_HOST,
        port=settings.CHROMA_PORT,
        settings=ChromaSettings(anonymized_telemetry=False),
    )
