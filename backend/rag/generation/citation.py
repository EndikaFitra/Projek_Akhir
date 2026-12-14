"""Citation parser (docs/RAG_PIPELINE.md § 9).

The model cites contexts as ``[n]``; this module maps each number to the chunk it refers
to. Numbers out of range are ignored, duplicates are dropped (first mention wins) and the
snippet is a whitespace-collapsed prefix of the chunk text.
"""

import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from rag.retrieval.hybrid import RetrievedChunk

_CITATION_RE = re.compile(r"\[(\d+)\]")
SNIPPET_CHARS = 200


@dataclass(frozen=True)
class Citation:
    """A cited retrieved chunk (``n`` is the 1-based context number)."""

    n: int
    chunk_id: str
    doc_id: str
    title: str | None
    bab: str | None
    pasal: str | None
    ayat: str | None
    snippet: str

    def to_dict(self) -> dict[str, Any]:
        """JSON-serializable form (SSE ``citations`` event, API responses)."""
        return asdict(self)


def snippet(text: str, limit: int = SNIPPET_CHARS) -> str:
    """Whitespace-collapsed prefix of ``text`` (ellipsis when truncated)."""
    collapsed = " ".join(text.split())
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 1].rstrip() + "…"


def parse_citations(answer: str, contexts: Sequence[RetrievedChunk]) -> list[Citation]:
    """Map ``[n]`` references in ``answer`` to ``contexts`` (1-based, in first-use order).

    Args:
        answer: Raw LLM answer.
        contexts: Retrieved chunks in the same order they were numbered in the prompt.

    Returns:
        One citation per distinct valid ``n``, in order of first appearance.
    """
    seen: set[int] = set()
    citations: list[Citation] = []
    for match in _CITATION_RE.finditer(answer):
        n = int(match.group(1))
        if n in seen or not 1 <= n <= len(contexts):
            continue
        seen.add(n)
        metadata = contexts[n - 1].metadata
        citations.append(
            Citation(
                n=n,
                chunk_id=contexts[n - 1].chunk_id,
                doc_id=contexts[n - 1].doc_id,
                title=_optional_str(metadata.get("title")),
                bab=_optional_str(metadata.get("bab")),
                pasal=_optional_str(metadata.get("pasal")),
                ayat=_optional_str(metadata.get("ayat")),
                snippet=snippet(contexts[n - 1].text),
            )
        )
    return citations


def _optional_str(value: Any) -> str | None:
    return None if value is None else str(value)
