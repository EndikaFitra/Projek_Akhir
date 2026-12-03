"""Tests for the BM25 sparse index (TASK-06)."""

import pickle
from pathlib import Path

import pytest

from rag.chunking.base import Chunk
from rag.stores.bm25_store import (
    STOPWORDS_PATH,
    BM25Index,
    build_index,
    load_stopwords,
    tokenize_id,
)


def _chunk(chunk_id: str, text: str) -> Chunk:
    return Chunk(chunk_id=chunk_id, doc_id="doc", method="recursive", index=0, text=text)


def _toy_chunks() -> list[Chunk]:
    return [
        _chunk("c-cuti", "Mahasiswa dapat mengajukan cuti akademik paling lama dua semester."),
        _chunk("c-skripsi", "Skripsi diuji oleh dosen penguji dalam sidang skripsi."),
        _chunk("c-wisuda", "Wisuda dilaksanakan setelah mahasiswa dinyatakan lulus yudisium."),
    ]


# --- tokenizer ----------------------------------------------------------------


def test_tokenize_case_folding_and_punctuation() -> None:
    assert tokenize_id("Mahasiswa, DOSEN; (Kurikulum)!", stopwords=set()) == [
        "mahasiswa",
        "dosen",
        "kurikulum",
    ]
    assert tokenize_id("#### Pasal 1 — Ketentuan:", stopwords=set()) == [
        "pasal",
        "1",
        "ketentuan",
    ]


def test_tokenize_keeps_digits_and_roman_numerals() -> None:
    assert tokenize_id("Pasal 12 ayat (2)") == ["pasal", "12", "ayat", "2"]
    assert tokenize_id("BAB IV Ketentuan") == ["bab", "iv", "ketentuan"]
    assert "2.75" in tokenize_id("IPK minimal 2.75.")
    assert "s1" in tokenize_id("Program S1 dan D4")


def test_tokenize_removes_stopwords() -> None:
    tokens = tokenize_id("Mahasiswa yang tidak hadir dan dosen dari jurusan")
    assert tokens == ["mahasiswa", "hadir", "dosen", "jurusan"]
    assert tokenize_id("dan ATAU", stopwords={"dan"}) == ["atau"]


def test_tokenize_empty() -> None:
    assert tokenize_id("") == []
    assert tokenize_id("  ,.;  \n") == []


# --- stopwords ----------------------------------------------------------------


def test_stopwords_file_loads() -> None:
    stop = load_stopwords()
    assert STOPWORDS_PATH.is_file()
    assert 200 <= len(stop) <= 400
    assert {"yang", "dan", "di", "untuk", "dengan", "adalah", "harus", "setiap"} <= stop
    assert not {"mahasiswa", "pasal", "akademik", "kuliah", "bab", "ayat"} & stop
    assert all(w == w.strip().lower() and " " not in w and not w.startswith("#") for w in stop)


def test_load_stopwords_custom_file(tmp_path: Path) -> None:
    path = tmp_path / "stop.txt"
    path.write_text("# komentar\n\nDan\n  yang  \n", encoding="utf-8")
    assert load_stopwords(path) == frozenset({"dan", "yang"})


# --- build_index ----------------------------------------------------------------


def test_build_index_keeps_input_order() -> None:
    chunks = _toy_chunks()
    index = build_index("recursive", chunks)
    assert index.method == "recursive"
    assert len(index) == 3
    assert index.chunk_ids == ["c-cuti", "c-skripsi", "c-wisuda"]
    assert len(index.tokenized_corpus) == len(index.chunk_ids)
    for chunk, tokens in zip(chunks, index.tokenized_corpus, strict=True):
        assert tokens == tokenize_id(chunk.text)
    assert index.bm25.corpus_size == 3
    assert index.bm25.k1 == 1.5
    assert index.bm25.b == 0.75


def test_build_index_custom_params() -> None:
    index = build_index("semantic", _toy_chunks(), k1=1.2, b=0.5)
    assert (index.bm25.k1, index.bm25.b) == (1.2, 0.5)


def test_build_index_empty_raises() -> None:
    with pytest.raises(ValueError):
        build_index("recursive", [])
    with pytest.raises(ValueError):
        build_index("recursive", iter(()))


def test_build_index_rejects_duplicates_and_token_free_corpus() -> None:
    with pytest.raises(ValueError):
        build_index("recursive", [_chunk("a", "cuti"), _chunk("a", "wisuda")])
    with pytest.raises(ValueError):
        build_index("recursive", [_chunk("a", "dan yang"), _chunk("b", "...")])


# --- persistence ----------------------------------------------------------------


def test_save_load_roundtrip(tmp_path: Path) -> None:
    index = build_index("recursive", _toy_chunks())
    path = tmp_path / "bm25" / "recursive.pkl"
    index.save(path)
    assert path.is_file()
    assert list(path.parent.iterdir()) == [path]  # no leftover .tmp
    loaded = BM25Index.load(path)
    assert loaded.method == "recursive"
    assert len(loaded) == len(index)
    assert loaded.chunk_ids == index.chunk_ids
    assert loaded.tokenized_corpus == index.tokenized_corpus
    for query in ("cuti akademik", "sidang skripsi", "wisuda lulus", "pasal 12"):
        assert loaded.search(query, k=3) == index.search(query, k=3)
        assert loaded.scores(query) == index.scores(query)


def test_save_overwrites_existing(tmp_path: Path) -> None:
    path = tmp_path / "recursive.pkl"
    build_index("recursive", _toy_chunks()).save(path)
    build_index("recursive", _toy_chunks()[:2]).save(path)
    assert len(BM25Index.load(path)) == 2
    assert not path.with_suffix(".pkl.tmp").exists()


@pytest.mark.parametrize("version", [None, 0, 2, "1"])
def test_load_unknown_version_raises(tmp_path: Path, version: object) -> None:
    index = build_index("recursive", _toy_chunks())
    payload = {
        "method": index.method,
        "chunk_ids": index.chunk_ids,
        "tokenized_corpus": index.tokenized_corpus,
        "bm25": index.bm25,
    }
    if version is not None:
        payload["version"] = version
    path = tmp_path / "old.pkl"
    path.write_bytes(pickle.dumps(payload))
    with pytest.raises(ValueError, match="version"):
        BM25Index.load(path)


def test_load_non_dict_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.pkl"
    path.write_bytes(pickle.dumps(["bukan", "indeks"]))
    with pytest.raises(ValueError):
        BM25Index.load(path)


# --- search ---------------------------------------------------------------------


def test_scores_align_with_chunk_ids() -> None:
    index = build_index("recursive", _toy_chunks())
    scores = index.scores("sidang skripsi")
    assert len(scores) == len(index)
    assert scores[1] > 0
    assert scores[1] == max(scores)


def test_search_ranking() -> None:
    index = build_index("recursive", _toy_chunks())
    assert [cid for cid, _ in index.search("cuti akademik", k=3)] == ["c-cuti"]
    assert index.search("sidang skripsi", k=3)[0][0] == "c-skripsi"
    hits = index.search("Bagaimana syarat wisuda dan yudisium?", k=3)
    assert hits[0][0] == "c-wisuda"
    assert all(score > 0 for _, score in hits)
    assert [s for _, s in hits] == sorted((s for _, s in hits), reverse=True)


def test_search_ties_follow_chunk_order() -> None:
    chunks = [_chunk(f"c{i}", f"topik{i} kalender semester") for i in range(4)]
    chunks.append(_chunk("c-other", "wisuda yudisium lulus"))
    index = build_index("recursive", chunks)
    hits = index.search("kalender", k=10)
    assert [cid for cid, _ in hits] == ["c0", "c1", "c2", "c3"]
    assert len({score for _, score in hits}) == 1


def test_search_allowed_filter() -> None:
    index = build_index("recursive", _toy_chunks())
    query = "mahasiswa cuti wisuda"
    unfiltered = [cid for cid, _ in index.search(query, k=3)]
    assert set(unfiltered) == {"c-cuti", "c-wisuda"}
    assert [cid for cid, _ in index.search(query, k=3, allowed={"c-wisuda"})] == ["c-wisuda"]
    assert index.search(query, k=3, allowed=[]) == []
    assert index.search("cuti", k=3, allowed=("c-skripsi",)) == []


def test_search_k_respected() -> None:
    index = build_index("recursive", _toy_chunks())
    query = "mahasiswa cuti skripsi wisuda"
    assert len(index.search(query, k=3)) == 3
    assert len(index.search(query, k=1)) == 1
    assert index.search(query, k=1) == index.search(query, k=3)[:1]
    assert index.search(query, k=0) == []
    assert index.search(query, k=-5) == []


def test_search_stopword_only_or_unknown_query() -> None:
    index = build_index("recursive", _toy_chunks())
    assert index.search("yang dan di dari untuk", k=3) == []
    assert index.search("", k=3) == []
    assert index.search("kata_asing_sekali", k=3) == []
    assert index.scores("yang dan") == [0.0, 0.0, 0.0]
