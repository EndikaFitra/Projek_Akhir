"""Chunker registry: ``get_chunker(name, config)``."""

from collections.abc import Callable

from rag.chunking.base import Chunker
from rag.chunking.hierarchical import HierarchicalChunker
from rag.chunking.recursive import RecursiveChunker
from rag.chunking.semantic import SemanticChunker
from rag.config import RAGConfig

_FACTORIES: dict[str, Callable[[RAGConfig], Chunker]] = {
    "recursive": RecursiveChunker,
    "hierarchical": HierarchicalChunker,
    "semantic": SemanticChunker,
}

METHODS: tuple[str, ...] = ("recursive", "hierarchical", "semantic")


def register(name: str, factory: Callable[[RAGConfig], Chunker]) -> None:
    """Register a chunker factory (used by later methods)."""
    _FACTORIES[name] = factory


def available() -> list[str]:
    """Names of registered chunkers."""
    return sorted(_FACTORIES)


def get_chunker(name: str, config: RAGConfig | None = None) -> Chunker:
    """Instantiate the chunker registered under ``name``.

    Raises:
        KeyError: Unknown or not yet implemented method.
    """
    try:
        factory = _FACTORIES[name]
    except KeyError:
        raise KeyError(f"unknown chunking method {name!r}; available: {available()}") from None
    return factory(config or RAGConfig())
