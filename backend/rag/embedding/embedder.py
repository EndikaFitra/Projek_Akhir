"""Dense embedder (docs/RAG_PIPELINE.md § 3).

`Embedder` adapts a `sentence_transformers.SentenceTransformer` to LangChain's
`Embeddings` interface: normalized vectors, no query/passage prefix (bge-m3), fixed batch
size. The model is loaded lazily on first use; `get_embedder` returns one cached instance
per ``(model, device, batch_size)`` so the model is loaded at most once per process.
"""

import threading
from collections.abc import Sequence
from functools import lru_cache
from typing import Any, Protocol, cast

from langchain_core.embeddings import Embeddings

from rag.config import RAGConfig

DEFAULT_MODEL = "BAAI/bge-m3"
DEFAULT_DEVICE = "cpu"
MAX_SEQ_TOKENS = 1024
"""Tokenizer truncation limit. Chunks are <= 512 tokens, so this only affects malformed
"sentences" (tables/paragraphs without punctuation) that would otherwise pad a whole batch."""

MAX_BATCH_CHARS = 16_000
"""Character budget per encode call (≈ 32 normal sentences); keeps one very long text from
being padded against many short ones, which caused multi-GB activation spikes on CPU."""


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
        self._lock = threading.Lock()
        """One `encode` at a time. The runner evaluates methods in parallel threads, and
        concurrent forward passes each allocate their own activation buffer — enough to
        exhaust a 6 GB card. Serialising costs little: encoding is a small share of a run."""

    @property
    def model(self) -> EncoderModel:
        """The underlying encoder, loading it on first access."""
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(self.model_name, device=self.device)
            # Cap the tokenizer length; SentenceTransformer pads every batch to the longest
            # member, so a single 8k-token "sentence" used to blow up CPU memory.
            current = getattr(model, "max_seq_length", None)
            if isinstance(current, int) and current > MAX_SEQ_TOKENS:
                model.max_seq_length = MAX_SEQ_TOKENS
            # `encode` has a richer, overloaded signature; the subset we use matches.
            self._model = cast(EncoderModel, model)
        return self._model

    def _batches(self, lengths: Sequence[int]) -> list[list[int]]:
        """Group indices into batches bounded by count and character budget.

        Indices are ordered by increasing text length so a batch holds texts of similar
        length: the encoder pads every batch to its longest member, so mixing short
        sentences with a long one wastes most of the compute. Callers restore the
        original order from the returned indices.
        """
        order = sorted(range(len(lengths)), key=lambda i: lengths[i])
        batches: list[list[int]] = []
        batch: list[int] = []
        chars = 0
        for index in order:
            size = lengths[index]
            if batch and (len(batch) >= self.batch_size or chars + size > MAX_BATCH_CHARS):
                batches.append(batch)
                batch = []
                chars = 0
            batch.append(index)
            chars += size
        if batch:
            batches.append(batch)
        return batches

    def _encode(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = [[] for _ in texts]
        with self._lock:
            for batch in self._batches([len(t) for t in texts]):
                encoded = self.model.encode(
                    [texts[i] for i in batch],
                    batch_size=self.batch_size,
                    normalize_embeddings=True,
                    convert_to_numpy=True,
                    show_progress_bar=False,
                )
                for index, row in zip(batch, encoded, strict=True):
                    vectors[index] = [float(x) for x in row]
        return vectors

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
