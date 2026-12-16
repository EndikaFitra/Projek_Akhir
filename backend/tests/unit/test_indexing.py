"""Tests for `rag.indexing.pipeline` (local Chroma + fake embedder)."""

import json
from pathlib import Path
from typing import Any

import chromadb
import pytest

from rag.chunking.base import Chunk
from rag.chunking.pipeline import chunk_to_json
from rag.cli import main
from rag.config import RAGConfig
from rag.embedding.embedder import Embedder
from rag.indexing import pipeline
from rag.stores.bm25_store import BM25Index
from rag.stores.chroma_store import ChromaStore

DIM = 3


class FakeEmbedder(Embedder):
    """Deterministic embedder: no model download."""

    def __init__(self) -> None:
        super().__init__(model_name="fake", device="cpu", batch_size=2)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(t) % 7 + 1), 1.0, 0.5] for t in texts]


def make_chunk(index: int, *, doc_id: str = "doc-a", text: str | None = None) -> Chunk:
    body = text if text is not None else f"Pasal {index} ayat (1) teks."
    return Chunk(
        chunk_id=f"{doc_id}-recursive-{index}",
        doc_id=doc_id,
        method="recursive",
        index=index,
        text=body,
        metadata={
            "title": "Peraturan Akademik",
            "category": "akademik",
            "year": 2024,
            "source_url": None,
            "heading_path": ["BAB I", f"Pasal {index + 1}"],
            "bab": "BAB I",
            "pasal": f"Pasal {index + 1}",
            "ayat": "(1)",
            "n_tokens": 8,
        },
    )


def write_chunks(path: Path, chunks: list[Chunk]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(chunk_to_json(c) + "\n" for c in chunks), encoding="utf-8")


@pytest.fixture
def config(tmp_path: Path) -> RAGConfig:
    return RAGConfig(artifacts_dir=tmp_path)


@pytest.fixture
def client(tmp_path: Path) -> Any:
    return chromadb.PersistentClient(path=str(tmp_path / "chroma"))


def store_factory(client: Any) -> Any:
    return lambda method, _cfg: ChromaStore(method, client)


def test_index_method_writes_chroma_bm25_and_manifest(config: RAGConfig, client: Any) -> None:
    chunks = [make_chunk(i) for i in range(3)]
    write_chunks(config.chunks_dir / "recursive.jsonl", chunks)
    # BM25 dir is derived from artifacts_dir.
    results, manifest_path = pipeline.index_methods(
        ["recursive"],
        config=config,
        store_factory=store_factory(client),
        embedder=FakeEmbedder(),
    )

    assert len(results) == 1
    result = results[0]
    assert (result.n_chunks, result.n_chroma, result.n_bm25, result.n_deleted) == (3, 3, 3, 0)
    assert (config.bm25_dir / "recursive.pkl").is_file()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    methods = manifest["methods"]
    assert methods["recursive"]["collection"] == "chunks_recursive"
    assert methods["recursive"]["n_chunks"] == 3
    assert methods["recursive"]["n_chroma"] == 3
    assert methods["recursive"]["n_bm25"] == 3
    assert manifest["params"]["embedding_model"] == config.embedding_model
    assert BM25Index.load(config.bm25_dir / "recursive.pkl").chunk_ids == [
        c.chunk_id for c in chunks
    ]


def test_reindex_is_idempotent(config: RAGConfig, client: Any) -> None:
    write_chunks(config.chunks_dir / "recursive.jsonl", [make_chunk(i) for i in range(3)])
    factory = store_factory(client)
    pipeline.index_methods(
        ["recursive"], config=config, store_factory=factory, embedder=FakeEmbedder()
    )
    results, _ = pipeline.index_methods(
        ["recursive"], config=config, store_factory=factory, embedder=FakeEmbedder()
    )

    assert results[0].n_chroma == 3
    assert results[0].n_deleted == 0
    assert ChromaStore("recursive", client).count() == 3


def test_reindex_deletes_stale_vectors(config: RAGConfig, client: Any) -> None:
    write_chunks(config.chunks_dir / "recursive.jsonl", [make_chunk(i) for i in range(3)])
    factory = store_factory(client)
    pipeline.index_methods(
        ["recursive"], config=config, store_factory=factory, embedder=FakeEmbedder()
    )

    write_chunks(config.chunks_dir / "recursive.jsonl", [make_chunk(0)])
    results, _ = pipeline.index_methods(
        ["recursive"], config=config, store_factory=factory, embedder=FakeEmbedder()
    )

    assert results[0].n_deleted == 2
    assert ChromaStore("recursive", client).count() == 1


def test_index_method_rejects_foreign_chunks(config: RAGConfig, client: Any) -> None:
    chunk = make_chunk(0)
    other = Chunk(
        chunk_id="x",
        doc_id=chunk.doc_id,
        method="semantic",
        index=0,
        text=chunk.text,
        metadata=chunk.metadata,
    )
    with pytest.raises(ValueError, match="tidak cocok"):
        pipeline.index_method(
            "recursive",
            [other],
            config=config,
            store=ChromaStore("recursive", client),
            embedder=FakeEmbedder(),
        )


def test_load_chunks_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match=r"rag\.cli chunk"):
        pipeline.load_chunks(tmp_path / "missing.jsonl")


def test_cli_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path))
    write_chunks(tmp_path / "chunks" / "recursive.jsonl", [make_chunk(i) for i in range(2)])
    client = chromadb.PersistentClient(path=str(tmp_path / "chroma"))
    monkeypatch.setattr("rag.stores.chroma_store.chromadb.HttpClient", lambda **_: client)
    monkeypatch.setattr("rag.indexing.pipeline.get_embedder", lambda *_, **__: FakeEmbedder())

    assert main(["index", "--method", "recursive"]) == 0
    assert (tmp_path / "index" / "manifest.json").is_file()
    assert ChromaStore("recursive", client).count() == 2


def test_cli_index_missing_chunks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path))
    assert main(["index", "--method", "recursive"]) == 1
