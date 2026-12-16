"""Recursive chunker (docs/RAG_PIPELINE.md § 2.1).

Splits normalized markdown with `RecursiveCharacterTextSplitter` measured in
``cl100k_base`` tokens, ignoring headings as boundaries. Hierarchy metadata is attached
afterwards from each chunk's character offset (citations only).
"""

from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag.chunking.base import (
    ENCODING_NAME,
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
from rag.config import RAGConfig

SEPARATORS = ["\n\n", "\n", ". ", " ", ""]


def make_splitter(chunk_size: int, chunk_overlap: int) -> RecursiveCharacterTextSplitter:
    """Token-measured recursive splitter with the spec separators."""
    return RecursiveCharacterTextSplitter.from_tiktoken_encoder(
        encoding_name=ENCODING_NAME,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=SEPARATORS,
        disallowed_special=(),
    )


def split_text_bounded(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Split ``text`` so that every piece has at most ``chunk_size`` tokens.

    The splitter sums token counts of sub-pieces, which can differ by a few tokens from
    the count of the joined piece; oversize pieces are split again with a smaller budget.
    """
    pieces: list[str] = []
    for piece in make_splitter(chunk_size, chunk_overlap).split_text(text):
        budget = chunk_size
        sub = [piece]
        while any(count_tokens(p) > chunk_size for p in sub):
            budget = max(1, budget - max(8, budget // 10))
            sub = make_splitter(budget, min(chunk_overlap, budget // 4)).split_text(piece)
        pieces.extend(sub)
    return pieces


class RecursiveChunker:
    """`Chunker` implementation for the ``recursive`` method."""

    name = "recursive"

    def __init__(self, config: RAGConfig | None = None) -> None:
        cfg = config or RAGConfig()
        self.chunk_size = cfg.chunk_size
        self.chunk_overlap = cfg.chunk_overlap
        self.min_chunk_tokens = cfg.min_chunk_tokens

    def split(self, doc: NormalizedDocument) -> list[Chunk]:
        markdown = doc.markdown
        pieces = split_text_bounded(markdown, self.chunk_size, self.chunk_overlap)
        starts = locate_pieces(markdown, pieces)
        spans = merge_small_spans(
            markdown,
            [(s, s + len(p)) for s, p in zip(starts, pieces, strict=True)],
            self.min_chunk_tokens,
            self.chunk_size,
        )
        headings = HeadingMap(markdown)
        chunks: list[Chunk] = []
        for index, (start, end) in enumerate(spans):
            text = markdown[start:end]
            ctx = headings.context_at(content_offset(markdown, start))
            metadata = base_metadata(doc, ctx, text)
            metadata["start"] = start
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
