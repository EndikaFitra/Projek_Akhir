"""BM25 sparse index (docs/RAG_PIPELINE.md § 5).

* `tokenize_id` — lowercase, strip punctuation (digits and roman numerals survive as
  tokens, so ``pasal 12`` / ``bab iv`` stay searchable), split, drop Indonesian
  stopwords from ``rag/retrieval/stopwords_id.txt``. No stemming.
* `BM25Index` — ``rank_bm25.BM25Okapi`` over the chunks of one chunking method, persisted
  as ``artifacts/bm25/{method}.pkl`` (``{version, method, chunk_ids, tokenized_corpus,
  bm25}``). Indexes are rebuilt from scratch whenever documents change; saving is atomic
  and file I/O is serialized by a process-wide lock so readers never see a partial file.

Importing this module has no side effects (the stopword list is read on first use).
"""

import pickle
import re
import threading
from collections.abc import Collection, Iterable
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi

from rag.chunking.base import Chunk

STOPWORDS_PATH: Path = Path(__file__).resolve().parents[1] / "retrieval" / "stopwords_id.txt"
"""Static Indonesian stopword list (one word per line, ``#`` comments)."""

FORMAT_VERSION = 1
"""Version of the pickled payload written by `BM25Index.save`."""

# Decimal numbers ("2.75", "3,00") stay one token; otherwise any run of letters/digits
# (``pasal``, ``12``, ``iv``, ``d4``, ``s1``). Punctuation and ``_`` separate tokens.
_TOKEN_RE = re.compile(r"\d+(?:[.,]\d+)+|[^\W_]+")

_IO_LOCK = threading.RLock()


def load_stopwords(path: Path = STOPWORDS_PATH) -> frozenset[str]:
    """Read a stopword file.

    Args:
        path: UTF-8 file with one word per line; blank lines and lines starting with
            ``#`` are ignored.

    Returns:
        The lower-cased stopwords.
    """
    words: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        word = line.strip().lower()
        if word and not word.startswith("#"):
            words.add(word)
    return frozenset(words)


@lru_cache(maxsize=1)
def _default_stopwords() -> frozenset[str]:
    return load_stopwords(STOPWORDS_PATH)


def tokenize_id(text: str, stopwords: AbstractSet[str] | None = None) -> list[str]:
    """Tokenize Indonesian text for BM25.

    Args:
        text: Raw text (markdown is fine; heading marks and punctuation are dropped).
        stopwords: Words to drop; defaults to ``rag/retrieval/stopwords_id.txt``. Pass an
            empty set to keep every token.

    Returns:
        Lower-cased tokens in text order.
    """
    stop = _default_stopwords() if stopwords is None else stopwords
    return [tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in stop]


@dataclass
class BM25Index:
    """BM25 index over the chunks of one chunking method.

    Attributes:
        method: Chunking method name (``"recursive"`` ...).
        chunk_ids: Chunk ids, aligned with ``tokenized_corpus`` and BM25 document order.
        tokenized_corpus: `tokenize_id` output for each chunk text.
        bm25: Fitted ``BM25Okapi`` model.
    """

    method: str
    chunk_ids: list[str]
    tokenized_corpus: list[list[str]]
    bm25: BM25Okapi

    def __len__(self) -> int:
        """Number of indexed chunks."""
        return len(self.chunk_ids)

    def save(self, path: Path) -> None:
        """Persist the index atomically (write ``<path>.tmp`` then replace ``path``).

        Args:
            path: Destination ``.pkl`` file; parent directories are created.
        """
        payload: dict[str, Any] = {
            "version": FORMAT_VERSION,
            "method": self.method,
            "chunk_ids": self.chunk_ids,
            "tokenized_corpus": self.tokenized_corpus,
            "bm25": self.bm25,
        }
        tmp = path.with_suffix(path.suffix + ".tmp")
        with _IO_LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with tmp.open("wb") as fh:
                    pickle.dump(payload, fh, protocol=pickle.HIGHEST_PROTOCOL)
                tmp.replace(path)
            finally:
                tmp.unlink(missing_ok=True)

    @classmethod
    def load(cls, path: Path) -> "BM25Index":
        """Load an index written by `save`.

        Only load files produced by this pipeline: the payload is a pickle.

        Args:
            path: ``.pkl`` file.

        Returns:
            The index.

        Raises:
            ValueError: Unknown payload format or version, or misaligned fields.
        """
        with _IO_LOCK, path.open("rb") as fh:
            payload = pickle.load(fh)  # trusted artifact written by `save`
        if not isinstance(payload, dict):
            raise ValueError(f"{path}: not a BM25 index payload")
        version = payload.get("version")
        if version != FORMAT_VERSION:
            raise ValueError(f"{path}: unsupported BM25 index version {version!r}")
        index = cls(
            method=str(payload["method"]),
            chunk_ids=list(payload["chunk_ids"]),
            tokenized_corpus=[list(toks) for toks in payload["tokenized_corpus"]],
            bm25=payload["bm25"],
        )
        if len(index.tokenized_corpus) != len(index.chunk_ids):
            raise ValueError(f"{path}: chunk_ids and tokenized_corpus lengths differ")
        return index

    def scores(self, query: str) -> list[float]:
        """BM25 score of every chunk for ``query``.

        Args:
            query: Raw query text (tokenized with `tokenize_id`).

        Returns:
            One score per chunk, in ``chunk_ids`` order.
        """
        tokens = tokenize_id(query)
        if not tokens or not self.bm25.avgdl:
            return [0.0] * len(self.chunk_ids)
        return [float(s) for s in self.bm25.get_scores(tokens)]

    def search(
        self, query: str, k: int, allowed: Collection[str] | None = None
    ) -> list[tuple[str, float]]:
        """Top-``k`` chunks for ``query``.

        Args:
            query: Raw query text.
            k: Maximum number of results; ``k <= 0`` returns ``[]``.
            allowed: If given, only these chunk ids are eligible (e.g. active documents).

        Returns:
            ``(chunk_id, score)`` pairs, highest score first, ties in ``chunk_ids`` order.
            Chunks with a zero score (no query term) are omitted; negative BM25 scores are
            kept because ``rank_bm25`` gives them to terms present in most documents.
        """
        if k <= 0:
            return []
        allowed_set = None if allowed is None else set(allowed)
        hits = [
            (i, score)
            for i, score in enumerate(self.scores(query))
            if score != 0 and (allowed_set is None or self.chunk_ids[i] in allowed_set)
        ]
        hits.sort(key=lambda hit: (-hit[1], hit[0]))
        return [(self.chunk_ids[i], score) for i, score in hits[:k]]


def build_index(
    method: str,
    chunks: Iterable[Chunk],
    *,
    k1: float = 1.5,
    b: float = 0.75,
    stopwords: AbstractSet[str] | None = None,
) -> BM25Index:
    """Build a BM25 index from chunks, keeping their input order.

    Args:
        method: Chunking method name.
        chunks: Chunks to index (callers pass them in a deterministic order).
        k1: BM25 term-frequency saturation.
        b: BM25 length normalization.
        stopwords: Stopwords for `tokenize_id`; defaults to the static list. Queries are
            always tokenized with the default list, so override only for tests.

    Returns:
        The fitted index.

    Raises:
        ValueError: No chunks, duplicate chunk ids, or no tokens left after stopword
            removal in any chunk.
    """
    chunk_ids: list[str] = []
    corpus: list[list[str]] = []
    for chunk in chunks:
        chunk_ids.append(chunk.chunk_id)
        corpus.append(tokenize_id(chunk.text, stopwords))
    if not chunk_ids:
        raise ValueError(f"cannot build a BM25 index for {method!r}: no chunks")
    if len(set(chunk_ids)) != len(chunk_ids):
        raise ValueError(f"duplicate chunk ids in BM25 corpus for {method!r}")
    if not any(corpus):
        # BM25Okapi divides by the vocabulary size and would raise ZeroDivisionError.
        raise ValueError(f"cannot build a BM25 index for {method!r}: no indexable tokens")
    return BM25Index(method, chunk_ids, corpus, BM25Okapi(corpus, k1=k1, b=b))
