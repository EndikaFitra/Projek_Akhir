"""Tests for `rag.stores.chroma_store` (local Chroma, no server)."""

from pathlib import Path
from typing import Any

import chromadb
import pytest

from rag.chunking.base import Chunk
from rag.stores.chroma_store import ChromaStore, collection_name, to_chroma_metadata


def make_chunk(
    index: int = 0,
    *,
    doc_id: str = "doc-a",
    method: str = "recursive",
    text: str = "Pasal 25 ayat (2) mahasiswa wajib cuti.",
    **metadata: Any,
) -> Chunk:
    base: dict[str, Any] = {
        "title": "Peraturan Akademik",
        "category": "akademik",
        "year": 2024,
        "source_url": None,
        "heading_path": ["BAB V", "Pasal 25"],
        "bab": "BAB V",
        "pasal": "Pasal 25",
        "ayat": "(2)",
        "n_tokens": 10,
    }
    base.update(metadata)
    return Chunk(
        chunk_id=f"{doc_id}-{method}-{index}",
        doc_id=doc_id,
        method=method,
        index=index,
        text=text,
        metadata=base,
    )


@pytest.fixture
def store(tmp_path: Path) -> ChromaStore:
    client = chromadb.PersistentClient(path=str(tmp_path / "chroma"))
    return ChromaStore("recursive", client)


def test_collection_name() -> None:
    assert collection_name("semantic") == "chunks_semantic"


def test_metadata_is_primitive_and_joins_heading_path() -> None:
    md = to_chroma_metadata(make_chunk())
    assert md["doc_id"] == "doc-a"
    assert md["method"] == "recursive"
    assert md["index"] == 0
    assert md["is_active"] is True
    assert md["heading_path"] == "BAB V > Pasal 25"
    assert md["year"] == 2024
    assert "source_url" not in md  # None values are omitted


def test_upsert_then_query_orders_by_distance(store: ChromaStore) -> None:
    chunks = [make_chunk(i, text=f"teks {i}") for i in range(3)]
    vectors = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    assert store.upsert(chunks, vectors) == 3
    assert store.count() == 3

    hits = store.query([0.9, 0.1, 0.0], k=3)

    assert [h.chunk_id for h in hits] == [c.chunk_id for c in chunks]
    assert hits[0].text == "teks 0"
    assert hits[0].distance < hits[1].distance
    assert hits[0].metadata["pasal"] == "Pasal 25"


def test_upsert_is_idempotent(store: ChromaStore) -> None:
    chunks = [make_chunk(0), make_chunk(1)]
    vectors = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
    store.upsert(chunks, vectors)
    store.upsert(chunks, vectors)
    assert store.count() == 2
    assert sorted(store.ids()) == sorted(c.chunk_id for c in chunks)


def test_upsert_length_mismatch(store: ChromaStore) -> None:
    with pytest.raises(ValueError, match="tidak sama panjang"):
        store.upsert([make_chunk(0)], [])


def test_delete_by_doc(store: ChromaStore) -> None:
    chunks = [make_chunk(0, doc_id="a"), make_chunk(1, doc_id="a"), make_chunk(0, doc_id="b")]
    store.upsert(chunks, [[1.0, 0.0, 0.0]] * 3)

    assert store.delete_by_doc(["a"]) == 1
    assert store.count() == 1
    assert store.ids() == [chunks[2].chunk_id]


def test_delete_stale(store: ChromaStore) -> None:
    chunks = [make_chunk(i) for i in range(3)]
    store.upsert(chunks, [[1.0, 0.0, 0.0]] * 3)

    assert store.delete_stale([chunks[0].chunk_id, chunks[2].chunk_id]) == 1
    assert sorted(store.ids()) == sorted([chunks[0].chunk_id, chunks[2].chunk_id])


def test_query_defaults_to_active_documents(store: ChromaStore) -> None:
    store.upsert([make_chunk(0, text="aktif")], [[1.0, 0.0, 0.0]])
    store.collection.upsert(
        ids=["inactive"],
        embeddings=[[1.0, 0.0, 0.0]],
        documents=["nonaktif"],
        metadatas=[{"doc_id": "doc-b", "is_active": False}],
    )

    active = store.query([1.0, 0.0, 0.0], k=5)
    assert [h.chunk_id for h in active] == [make_chunk(0).chunk_id]

    inactive = store.query([1.0, 0.0, 0.0], k=5, where={"is_active": False})
    assert [h.chunk_id for h in inactive] == ["inactive"]


def test_query_empty_collection(store: ChromaStore) -> None:
    assert store.query([1.0, 0.0, 0.0], k=5) == []


def test_query_k_zero(store: ChromaStore) -> None:
    store.upsert([make_chunk(0)], [[1.0, 0.0, 0.0]])
    assert store.query([1.0, 0.0, 0.0], k=0) == []
