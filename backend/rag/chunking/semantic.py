"""Semantic chunker (docs/RAG_PIPELINE.md § 2.3).

Sentences come from `rag.chunking.sentences.split_sentences` (Indonesian-aware, spans
into the source markdown). Breakpoints are computed by langchain-experimental's
`SemanticChunker` (buffered sentence windows → cosine distance between consecutive
windows → threshold, e.g. 95th percentile), so the experiment uses the reference
implementation while chunk offsets stay exact. Groups larger than ``chunk_size`` tokens
are split recursively; groups below ``min_chunk_tokens`` are merged into a neighbour.
Hierarchy metadata is attached afterwards from each chunk's offset (citations only).
"""

import warnings
from typing import TYPE_CHECKING

from langchain_core.embeddings import Embeddings

from rag.chunking.base import (
    Chunk,
    HeadingMap,
    NormalizedDocument,
    base_metadata,
    content_offset,
    count_tokens,
    locate_pieces,
    make_chunk_id,
    merge_small_spans,
)
from rag.chunking.recursive import split_text_bounded
from rag.chunking.sentences import split_sentences
from rag.config import RAGConfig

if TYPE_CHECKING:
    from langchain_experimental.text_splitter import SemanticChunker as LCSemanticChunker

MIN_SENTENCES = 3
"""Documents with fewer sentences form a single group (no meaningful percentile)."""


def _make_lc_chunker(
    embeddings: Embeddings, buffer_size: int, threshold_type: str, threshold_amount: float
) -> "LCSemanticChunker":
    """Instantiate langchain-experimental's `SemanticChunker` (silencing its sunset warning)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        from langchain_experimental.text_splitter import SemanticChunker as LCSemanticChunker

        return LCSemanticChunker(
            embeddings,
            buffer_size=buffer_size,
            breakpoint_threshold_type=threshold_type,  # type: ignore[arg-type]
            breakpoint_threshold_amount=threshold_amount,
        )


class SemanticChunker:
    """`Chunker` implementation for the ``semantic`` method.

    Args:
        config: Pipeline configuration (limits, breakpoint parameters, embedding model).
        embeddings: Embedding model; defaults to the shared `get_embedder` singleton for
            ``config.embedding_model``, resolved on first `split` (so constructing the
            chunker never loads a model).
    """

    name = "semantic"

    def __init__(
        self, config: RAGConfig | None = None, embeddings: Embeddings | None = None
    ) -> None:
        cfg = config or RAGConfig()
        self.config = cfg
        self.chunk_size = cfg.chunk_size
        self.chunk_overlap = cfg.chunk_overlap
        self.min_chunk_tokens = cfg.min_chunk_tokens
        self._embeddings = embeddings
        self._lc: LCSemanticChunker | None = None

    @property
    def embeddings(self) -> Embeddings:
        """The embedding model (loaded lazily from the config if not injected)."""
        if self._embeddings is None:
            from rag.embedding.embedder import get_embedder

            cfg = self.config
            self._embeddings = get_embedder(
                cfg.embedding_model, cfg.embedding_device, cfg.embedding_batch_size
            )
        return self._embeddings

    def _lc_chunker(self) -> "LCSemanticChunker":
        if self._lc is None:
            cfg = self.config
            self._lc = _make_lc_chunker(
                self.embeddings,
                cfg.semantic_buffer_size,
                cfg.semantic_breakpoint_type,
                cfg.semantic_breakpoint_amount,
            )
        return self._lc

    def group_sentences(self, sentences: list[str]) -> list[tuple[int, int]]:
        """Group consecutive sentences at semantic breakpoints.

        Args:
            sentences: Sentence texts in document order.

        Returns:
            Inclusive ``(first, last)`` sentence index ranges, covering all sentences.
        """
        if not sentences:
            return []
        if len(sentences) < MIN_SENTENCES:
            return [(0, len(sentences) - 1)]
        lc = self._lc_chunker()
        # One embed_documents call per document (buffered sentence windows).
        distances, _ = lc._calculate_sentence_distances(sentences)
        threshold, breakpoint_array = lc._calculate_breakpoint_threshold(distances)
        groups: list[tuple[int, int]] = []
        first = 0
        for i, distance in enumerate(breakpoint_array):
            if distance > threshold:
                groups.append((first, i))
                first = i + 1
        if first < len(sentences):
            groups.append((first, len(sentences) - 1))
        return groups

    def _bounded_spans(self, markdown: str, span: tuple[int, int]) -> list[tuple[int, int]]:
        """Split ``span`` recursively if it exceeds ``chunk_size`` tokens."""
        start, end = span
        text = markdown[start:end]
        if count_tokens(text) <= self.chunk_size:
            return [span]
        pieces = split_text_bounded(text, self.chunk_size, self.chunk_overlap)
        starts = locate_pieces(text, pieces)
        return [(start + s, start + s + len(p)) for s, p in zip(starts, pieces, strict=True)]

    def split(self, doc: NormalizedDocument) -> list[Chunk]:
        """Split ``doc`` into semantic chunks.

        Args:
            doc: Normalized document.

        Returns:
            Chunks in document order; ``text`` is ``doc.markdown[start:end]``.
        """
        markdown = doc.markdown
        sentence_spans = split_sentences(markdown)
        if not sentence_spans:
            return []
        groups = self.group_sentences([markdown[s:e] for s, e in sentence_spans])
        spans: list[tuple[int, int]] = []
        for first, last in groups:
            group = (sentence_spans[first][0], sentence_spans[last][1])
            spans.extend(self._bounded_spans(markdown, group))
        spans = merge_small_spans(markdown, spans, self.min_chunk_tokens, self.chunk_size)
        headings = HeadingMap(markdown)
        chunks: list[Chunk] = []
        for index, (start, end) in enumerate(spans):
            text = markdown[start:end]
            ctx = headings.context_at(content_offset(markdown, start))
            metadata = base_metadata(doc, ctx, text)
            metadata["start"] = start
            metadata["end"] = end
            chunks.append(
                Chunk(
                    chunk_id=make_chunk_id(doc.doc_id, self.name, index, text),
                    doc_id=doc.doc_id,
                    method=self.name,
                    index=index,
                    text=text,
                    metadata=metadata,
                )
            )
        return chunks
