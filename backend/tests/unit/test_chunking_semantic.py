"""Tests for the semantic chunker with a deterministic fake embedding model (TASK-05)."""

import math
import re
import zlib
from pathlib import Path

import pytest
from langchain_core.embeddings import Embeddings

from rag.chunking.base import count_tokens
from rag.chunking.registry import available, get_chunker
from rag.chunking.semantic import SemanticChunker
from rag.config import RAGConfig
from rag.corpus.normalizer import normalize_markdown
from rag.corpus.types import CorpusDocument

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "corpus"
REQUIRED_KEYS = {
    "title",
    "category",
    "year",
    "source_url",
    "heading_path",
    "bab",
    "pasal",
    "ayat",
    "n_tokens",
}
TOPICS = ("topika", "topikb", "topikc")
_HASH_DIMS = 16


class FakeEmbeddings(Embeddings):
    """Topic counts (dominant) + hashed bag of words, L2-normalized; records calls."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def _vector(self, text: str) -> list[float]:
        words = re.findall(r"\w+", text.lower())
        topic = [10.0 * words.count(t) for t in TOPICS]
        hashed = [0.0] * _HASH_DIMS
        for w in words:
            if w not in TOPICS:
                hashed[zlib.crc32(w.encode()) % _HASH_DIMS] += 0.1
        vec = [*topic, *hashed, 0.01]
        norm = math.sqrt(sum(x * x for x in vec))
        return [x / norm for x in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


def _doc(markdown: str, doc_id: str = "doc") -> CorpusDocument:
    return CorpusDocument(
        doc_id=doc_id,
        title="Judul",
        category="04_Peraturan",
        year=2024,
        source_file=f"data/documents/{doc_id}.md",
        source_url=None,
        sha256="0" * 64,
        is_regulation=True,
        duplicate_of=None,
        markdown=markdown,
    )


def _fixture_doc(name: str) -> CorpusDocument:
    raw = (FIXTURES / name).read_text(encoding="utf-8")
    return _doc(normalize_markdown(raw).markdown, doc_id=name.removesuffix(".md"))


def _topic_text(n_per_topic: int = 10) -> str:
    sentences = [
        f"Kalimat {topic} nomor urut {i} membahas ketentuan akademik mahasiswa secara rinci."
        for topic in ("topikA", "topikB")
        for i in range(n_per_topic)
    ]
    return " ".join(sentences) + "\n"


def _regulation(words_per_ayat: int = 25) -> str:
    parts = ["# BAB I KETENTUAN UMUM", ""]
    for n in range(1, 7):
        topic = TOPICS[n % len(TOPICS)]
        parts += [f"#### Pasal {n} Judul {n}", ""]
        for ayat in range(1, 5):
            body = " ".join(f"kata{n}_{ayat}_{i}" for i in range(words_per_ayat))
            parts += [f"({ayat}) Mahasiswa {topic} wajib {body}.", ""]
    parts += ["# BAB II PENUTUP", "", "Peraturan ini berlaku sejak ditetapkan.", ""]
    return "\n".join(parts)


SMALL = RAGConfig(chunk_size=64, chunk_overlap=8)
DOCS = [
    pytest.param(_doc(_topic_text()), id="topics"),
    pytest.param(_doc(_regulation()), id="synthetic-regulation"),
    pytest.param(_fixture_doc("pa2024_excerpt.md"), id="pa2024"),
    pytest.param(_fixture_doc("pa2018_excerpt.md"), id="pa2018"),
    pytest.param(_fixture_doc("statuta_excerpt.md"), id="statuta"),
]


def _chunker(config: RAGConfig | None = None) -> SemanticChunker:
    return SemanticChunker(config, embeddings=FakeEmbeddings())


# --- breakpoints ------------------------------------------------------------


def test_splits_at_topic_change() -> None:
    text = _topic_text()
    chunks = _chunker(RAGConfig(min_chunk_tokens=1)).split(_doc(text))
    assert len(chunks) == 2
    assert "topikB" not in chunks[0].text
    assert "topikA" not in chunks[1].text
    assert chunks[1].text.startswith("Kalimat topikB nomor urut 0")


def test_group_sentences_uses_breakpoint_threshold() -> None:
    sentences = [f"topikA {i}." for i in range(10)] + [f"topikB {i}." for i in range(10)]
    groups = _chunker().group_sentences(sentences)
    assert groups == [(0, 9), (10, 19)]


def test_few_sentences_form_one_group() -> None:
    fake = FakeEmbeddings()
    chunker = SemanticChunker(embeddings=fake)
    assert chunker.group_sentences(["topikA satu.", "topikB dua."]) == [(0, 1)]
    assert chunker.group_sentences([]) == []
    assert fake.calls == []


def test_single_embed_call_per_document() -> None:
    fake = FakeEmbeddings()
    SemanticChunker(SMALL, embeddings=fake).split(_doc(_regulation()))
    assert len(fake.calls) == 1


def test_empty_document() -> None:
    assert _chunker().split(_doc("  \n\n ")) == []


# --- chunk contract -----------------------------------------------------------


@pytest.mark.parametrize("doc", DOCS)
@pytest.mark.parametrize("config", [RAGConfig(), SMALL], ids=["512", "64"])
def test_chunks_within_token_limit(doc: CorpusDocument, config: RAGConfig) -> None:
    chunks = _chunker(config).split(doc)
    assert chunks
    for c in chunks:
        assert c.metadata["n_tokens"] == count_tokens(c.text)
        assert c.metadata["n_tokens"] <= config.chunk_size


@pytest.mark.parametrize("doc", DOCS)
@pytest.mark.parametrize("config", [RAGConfig(), SMALL], ids=["512", "64"])
def test_chunks_are_substrings_covering_whole_text(doc: CorpusDocument, config: RAGConfig) -> None:
    md = doc.markdown
    covered = [False] * len(md)
    for c in _chunker(config).split(doc):
        start, end = c.metadata["start"], c.metadata["end"]
        assert md[start:end] == c.text
        assert c.text == c.text.strip()
        for i in range(start, end):
            covered[i] = True
    missing = [i for i, ch in enumerate(md) if not ch.isspace() and not covered[i]]
    assert missing == []


@pytest.mark.parametrize("doc", DOCS[1:])
def test_pasal_metadata_matches_enclosing_heading(doc: CorpusDocument) -> None:
    md = doc.markdown
    pasal_heads = [
        (m.start(), f"Pasal {m.group(1)}") for m in re.finditer(r"^#### Pasal (\w+)", md, re.M)
    ]
    bab_heads = [m.start() for m in re.finditer(r"^# ", md, re.M)]
    assert pasal_heads
    checked = 0
    for c in _chunker(SMALL).split(doc):
        start = c.metadata["start"]
        last_pasal = [p for p in pasal_heads if p[0] <= start]
        last_bab = max((b for b in bab_heads if b <= start), default=-1)
        if last_pasal and last_pasal[-1][0] > last_bab:
            assert c.metadata["pasal"] == last_pasal[-1][1]
            checked += 1
        else:
            assert c.metadata["pasal"] is None
    assert checked > 0


def test_regulation_metadata_values() -> None:
    chunks = _chunker(SMALL).split(_doc(_regulation()))
    assert {c.metadata["pasal"] for c in chunks} >= {f"Pasal {n}" for n in range(1, 7)}
    assert chunks[-1].metadata["bab"] == "BAB II"
    assert chunks[-1].metadata["pasal"] is None
    with_ayat = [c for c in chunks if c.text.startswith("(")]
    assert with_ayat
    assert all(c.metadata["ayat"] == c.text[: c.text.index(")") + 1] for c in with_ayat)


@pytest.mark.parametrize("doc", DOCS)
def test_metadata_and_ids(doc: CorpusDocument) -> None:
    chunks = _chunker(SMALL).split(doc)
    assert [c.index for c in chunks] == list(range(len(chunks)))
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    for c in chunks:
        assert set(c.metadata) >= REQUIRED_KEYS | {"start", "end"}
        assert c.method == "semantic"
        assert c.doc_id == doc.doc_id
        assert c.metadata["title"] == "Judul"
        assert c.metadata["category"] == "04_Peraturan"
        assert c.metadata["year"] == 2024
        assert c.metadata["source_url"] is None
        assert isinstance(c.metadata["heading_path"], list)


def test_small_chunks_merged_when_possible() -> None:
    cfg = RAGConfig(chunk_size=128, chunk_overlap=8, min_chunk_tokens=24)
    chunks = _chunker(cfg).split(_doc(_regulation(words_per_ayat=3)))
    assert len(chunks) > 1
    # Every chunk is either big enough or could not be merged without exceeding chunk_size.
    for i, c in enumerate(chunks):
        if c.metadata["n_tokens"] >= cfg.min_chunk_tokens:
            continue
        neighbours = [chunks[j] for j in (i - 1, i + 1) if 0 <= j < len(chunks)]
        assert all(
            c.metadata["n_tokens"] + n.metadata["n_tokens"] > cfg.chunk_size for n in neighbours
        )
    # Headings never remain isolated chunks here.
    assert not any(c.text.startswith("####") and "\n" not in c.text for c in chunks)


def test_deterministic() -> None:
    doc = _doc(_regulation())
    assert _chunker(SMALL).split(doc) == _chunker(SMALL).split(doc)


# --- registry / lazy model ------------------------------------------------------


def test_registry_does_not_load_model(monkeypatch: pytest.MonkeyPatch) -> None:
    import sentence_transformers

    def boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("model must not be loaded")

    monkeypatch.setattr(sentence_transformers, "SentenceTransformer", boom)
    assert "semantic" in available()
    chunker = get_chunker("semantic")
    assert isinstance(chunker, SemanticChunker)
    assert chunker.name == "semantic"
    assert chunker._embeddings is None


def test_default_embeddings_resolved_lazily_from_config(monkeypatch: pytest.MonkeyPatch) -> None:
    from rag.embedding import embedder as embedder_mod

    seen: list[tuple[str | None, str | None, int]] = []
    fake = FakeEmbeddings()

    def fake_get_embedder(
        model_name: str | None = None, device: str | None = None, batch_size: int = 32
    ) -> FakeEmbeddings:
        seen.append((model_name, device, batch_size))
        return fake

    monkeypatch.setattr(embedder_mod, "get_embedder", fake_get_embedder)
    cfg = RAGConfig(embedding_model="org/m", embedding_device="cpu", embedding_batch_size=8)
    chunker = SemanticChunker(cfg)
    assert seen == []
    chunker.split(_doc(_topic_text()))
    assert seen == [("org/m", "cpu", 8)]
    assert len(fake.calls) == 1


def test_lc_chunker_receives_config() -> None:
    cfg = RAGConfig(
        semantic_breakpoint_type="standard_deviation",
        semantic_breakpoint_amount=1.5,
        semantic_buffer_size=2,
    )
    fake = FakeEmbeddings()
    lc = SemanticChunker(cfg, embeddings=fake)._lc_chunker()
    assert type(lc).__module__ == "langchain_experimental.text_splitter"
    assert lc.embeddings is fake
    assert lc.buffer_size == cfg.semantic_buffer_size
    assert lc.breakpoint_threshold_type == cfg.semantic_breakpoint_type
    assert lc.breakpoint_threshold_amount == cfg.semantic_breakpoint_amount
