"""Dense embedder (docs/RAG_PIPELINE.md § 3).

`Embedder` adapts a `sentence_transformers.SentenceTransformer` to LangChain's
`Embeddings` interface: normalized vectors, no query/passage prefix (bge-m3), fixed batch
size. The model is loaded lazily on first use; `get_embedder` returns one cached instance
per ``(model, device, batch_size)`` so the model is loaded at most once per process.
"""

from collections.abc import Sequence
from functools import lru_cache
from typing import Any, Protocol, cast

from langchain_core.embeddings import Embeddings

from rag.config import RAGConfig

DEFAULT_MODEL = "BAAI/bge-m3"
DEFAULT_DEVICE = "cpu"


class EncoderModel(Protocol):
    """Subset of the `SentenceTransformer` API used by `Embedder`."""

    def encode(self, sentences: list[str], **kwargs: Any) -> Any:
        """Encode ``sentences`` into a 2-D array-like of floats."""
        ...

    def get_sentence_embedding_dimension(self) -> int | None:
        """Embedding dimension of the model."""
        ...


class Embedder(Embeddings):
    """LangChain `Embeddings` backed by a sentence-transformers model.

    Args:
        model_name: Hugging Face model id.
        device: Torch device (``"cpu"``, ``"cuda"``...).
        batch_size: Encoding batch size.
        model: Pre-built encoder (tests); when ``None`` the model is loaded on first use.
    """

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        device: str = DEFAULT_DEVICE,
        batch_size: int = 32,
        model: EncoderModel | None = None,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size
        self._model = model

    @property
    def model(self) -> EncoderModel:
        """The underlying encoder, loading it on first access."""
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(self.model_name, device=self.device)
            # `encode` has a richer, overloaded signature; the subset we use matches.
            self._model = cast(EncoderModel, model)
        return self._model

    def _encode(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self.model.encode(
            list(texts),
            batch_size=self.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [[float(x) for x in row] for row in vectors]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed documents (no prefix, L2-normalized).

        Args:
            texts: Texts to embed.

        Returns:
            One vector per text, in input order.
        """
        return self._encode(texts)

    def embed_query(self, text: str) -> list[float]:
        """Embed a query (no prefix, L2-normalized).

        Args:
            text: Query text.

        Returns:
            The query vector.
        """
        return self._encode([text])[0]

    @property
    def dimension(self) -> int:
        """Embedding dimension (loads the model if needed)."""
        dim = self.model.get_sentence_embedding_dimension()
        if dim is None:
            dim = len(self.embed_query("dimensi"))
        return int(dim)


@lru_cache(maxsize=4)
def _cached_embedder(model_name: str, device: str, batch_size: int) -> Embedder:
    return Embedder(model_name, device, batch_size)


def get_embedder(
    model_name: str | None = None, device: str | None = None, batch_size: int = 32
) -> Embedder:
    """Process-wide `Embedder` singleton per ``(model_name, device, batch_size)``.

    Args:
        model_name: Model id; defaults to ``RAGConfig().embedding_model``.
        device: Torch device; defaults to ``RAGConfig().embedding_device``.
        batch_size: Encoding batch size.

    Returns:
        The cached (lazily loading) embedder.
    """
    if model_name is None or device is None:
        cfg = RAGConfig()
        model_name = model_name or cfg.embedding_model
        device = device or cfg.embedding_device
    return _cached_embedder(model_name, device, batch_size)


def clear_embedder_cache() -> None:
    """Drop cached embedders (tests / freeing memory)."""
    _cached_embedder.cache_clear()
