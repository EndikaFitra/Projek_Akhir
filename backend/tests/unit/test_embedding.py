"""Tests for `rag.embedding.embedder` with a fake model (no download)."""

from typing import Any

import numpy as np
import pytest

from rag.embedding import embedder as embedder_mod
from rag.embedding.embedder import Embedder, clear_embedder_cache, get_embedder


class FakeModel:
    """Records `encode` calls and returns deterministic normalized vectors."""

    def __init__(self, dim: int = 4) -> None:
        self.dim = dim
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

    def encode(self, sentences: list[str], **kwargs: Any) -> np.ndarray:
        self.calls.append((list(sentences), kwargs))
        rows = []
        for s in sentences:
            v = np.arange(1, self.dim + 1, dtype=np.float32) * (len(s) + 1)
            rows.append(v / np.linalg.norm(v) if kwargs.get("normalize_embeddings") else v)
        return np.stack(rows)

    def get_sentence_embedding_dimension(self) -> int:
        return self.dim


def test_embed_documents_uses_batch_and_normalization() -> None:
    fake = FakeModel()
    emb = Embedder("m", "cpu", batch_size=7, model=fake)
    out = emb.embed_documents(["satu", "dua"])
    assert len(out) == 2
    assert all(len(v) == 4 for v in out)
    assert all(isinstance(x, float) for v in out for x in v)
    assert pytest.approx(sum(x * x for x in out[0])) == 1.0
    texts, kwargs = fake.calls[0]
    assert sorted(texts) == ["dua", "satu"]  # no prefix; batches are length-sorted
    assert kwargs["batch_size"] == 7
    assert kwargs["normalize_embeddings"] is True
    # Vectors are returned in input order even though the batch was length-sorted.
    assert out[0] == emb.embed_query("satu")
    assert out[1] == emb.embed_query("dua")


def test_embed_query_and_dimension() -> None:
    fake = FakeModel(dim=6)
    emb = Embedder("m", "cpu", model=fake)
    q = emb.embed_query("apa syarat lulus?")
    assert len(q) == 6
    assert fake.calls[0][0] == ["apa syarat lulus?"]
    assert emb.dimension == 6


def test_empty_input_does_not_call_model() -> None:
    fake = FakeModel()
    assert Embedder("m", "cpu", model=fake).embed_documents([]) == []
    assert fake.calls == []


def test_long_text_gets_its_own_batch() -> None:
    fake = FakeModel()
    emb = Embedder("m", "cpu", batch_size=32, model=fake)
    texts = ["pendek"] * 31 + ["x" * 20_000]

    out = emb.embed_documents(texts)

    assert len(out) == 32
    sizes = [len(call[0]) for call in fake.calls]
    assert sum(sizes) == 32
    assert max(sizes) < 32  # the 20k-char text is never padded against the short ones
    assert any(call[0] == ["x" * 20_000] for call in fake.calls)
    assert [t for call in fake.calls for t in call[0]][:31] == ["pendek"] * 31


def test_batches_are_length_sorted_but_output_order_is_input_order() -> None:
    fake = FakeModel()
    emb = Embedder("m", "cpu", batch_size=2, model=fake)
    texts = ["aaaaaaaa", "b", "cccccccccccc", "dd"]
    out = emb.embed_documents(texts)

    sent = [t for call in fake.calls for t in call[0]]
    assert sent == ["b", "dd", "aaaaaaaa", "cccccccccccc"]  # sorted by length, stable
    assert [v for v in out] == [emb._encode([t])[0] for t in texts]  # original order kept


def test_max_seq_length_is_capped_on_load(monkeypatch: pytest.MonkeyPatch) -> None:
    import sentence_transformers

    class LengthModel(FakeModel):
        max_seq_length = 8192

    monkeypatch.setattr(sentence_transformers, "SentenceTransformer", lambda *a, **k: LengthModel())
    emb = Embedder("org/model", "cpu")
    emb.embed_query("x")
    assert emb.model.max_seq_length == 1024  # type: ignore[attr-defined]


def test_model_loaded_lazily(monkeypatch: pytest.MonkeyPatch) -> None:
    import sentence_transformers

    created: list[tuple[str, str]] = []

    def fake_st(name: str, device: str) -> FakeModel:
        created.append((name, device))
        return FakeModel()

    monkeypatch.setattr(sentence_transformers, "SentenceTransformer", fake_st)
    emb = Embedder("org/model", "cpu")
    assert created == []
    emb.embed_query("x")
    emb.embed_query("y")
    assert created == [("org/model", "cpu")]


def test_get_embedder_cached_per_key(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_embedder_cache()
    try:
        a = get_embedder("m1", "cpu", 32)
        assert get_embedder("m1", "cpu", 32) is a
        assert get_embedder("m1", "cpu", 16) is not a
        assert get_embedder("m2", "cpu", 32) is not a
        assert a._model is None  # constructing never loads the model
    finally:
        clear_embedder_cache()


def test_get_embedder_defaults_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EMBEDDING_MODEL", "org/env-model")
    monkeypatch.setenv("EMBEDDING_DEVICE", "cuda")
    clear_embedder_cache()
    try:
        emb = get_embedder()
        assert (emb.model_name, emb.device, emb.batch_size) == ("org/env-model", "cuda", 32)
    finally:
        clear_embedder_cache()


def test_config_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    from rag.config import RAGConfig

    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    monkeypatch.delenv("EMBEDDING_DEVICE", raising=False)
    cfg = RAGConfig()
    assert cfg.embedding_model == embedder_mod.DEFAULT_MODEL == "BAAI/bge-m3"
    import torch

    assert cfg.embedding_device == ("cuda" if torch.cuda.is_available() else "cpu")
    assert cfg.embedding_batch_size == 32
    assert cfg.semantic_breakpoint_type == "percentile"
    assert cfg.semantic_breakpoint_amount == 95.0
    assert cfg.semantic_buffer_size == 1


def test_concurrent_encode_calls_are_serialized() -> None:
    import threading
    import time

    class SlowModel(FakeModel):
        def __init__(self) -> None:
            super().__init__()
            self.active = 0
            self.max_active = 0

        def encode(self, sentences: list[str], **kwargs: Any) -> np.ndarray:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            time.sleep(0.02)
            self.active -= 1
            return super().encode(sentences, **kwargs)

    fake = SlowModel()
    emb = Embedder("m", "cuda", batch_size=8, model=fake)
    threads = [threading.Thread(target=emb.embed_documents, args=(["a", "bb"],)) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert fake.max_active == 1  # one forward pass at a time, never overlapping
