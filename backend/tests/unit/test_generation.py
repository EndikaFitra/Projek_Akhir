"""Tests for prompts, citation parsing, LLM helpers and the rewriter."""

from dataclasses import dataclass, field
from typing import Any

import pytest

from rag.config import RAGConfig
from rag.generation.citation import parse_citations, snippet
from rag.generation.llm import (
    MissingLLMKeyError,
    extract_usage,
    get_chat_model,
    message_text,
)
from rag.generation.prompts import build_user_prompt, format_contexts
from rag.generation.rewriter import build_rewrite_messages, rewrite_query
from rag.retrieval.hybrid import RetrievedChunk


def context(
    n: int,
    *,
    title: str | None = "Peraturan Akademik",
    heading: list[str] | None = None,
    text: str = "Pasal 25 ayat (2) mahasiswa wajib cuti.",
    pasal: str | None = "Pasal 25",
    ayat: str | None = "(2)",
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=f"c{n}",
        doc_id="peraturan-akademik-2024",
        text=text,
        metadata={
            "title": title,
            "heading_path": heading if heading is not None else ["BAB V", "Pasal 25"],
            "bab": "BAB V",
            "pasal": pasal,
            "ayat": ayat,
        },
        dense_rank=1,
        bm25_rank=1,
        rrf_score=0.5,
    )


@dataclass
class FakeMessage:
    content: Any
    usage_metadata: dict[str, int] | None = None
    response_metadata: dict[str, Any] = field(default_factory=dict)


class FakeLLM:
    def __init__(self, reply: str = "jawaban") -> None:
        self.reply = reply
        self.calls: list[Any] = []

    def invoke(self, messages: Any) -> FakeMessage:
        self.calls.append(messages)
        return FakeMessage(self.reply)


def test_format_contexts_numbers_each_chunk() -> None:
    block = format_contexts([context(1), context(2, heading=["BAB VI", "Pasal 30"])])
    assert block.startswith("[1] (Peraturan Akademik — BAB V > Pasal 25)")
    assert "[2] (Peraturan Akademik — BAB VI > Pasal 30)" in block
    assert block.count("Pasal 25 ayat (2)") == 2


def test_format_contexts_without_title() -> None:
    block = format_contexts([context(1, title=None, heading=["BAB I"])])
    assert block.startswith("[1] (BAB I)")


def test_build_user_prompt_contains_question() -> None:
    prompt = build_user_prompt([context(1)], "Bagaimana prosedur cuti?")
    assert "KONTEKS:" in prompt
    assert "PERTANYAAN: Bagaimana prosedur cuti?" in prompt
    assert prompt.rstrip().endswith("JAWABAN:")


def test_parse_citations_maps_numbers_in_first_use_order() -> None:
    contexts = [context(1), context(2, heading=["BAB VI", "Pasal 30"])]
    answer = "Cuti diatur pada [2] dan diperkuat [1]; lihat juga [2] serta [9]."

    citations = parse_citations(answer, contexts)

    assert [c.n for c in citations] == [2, 1]
    assert citations[0].chunk_id == "c2"
    assert citations[0].pasal == "Pasal 25"
    assert citations[0].doc_id == "peraturan-akademik-2024"
    assert citations[0].snippet.startswith("Pasal 25 ayat (2)")
    assert all(c.n <= len(contexts) for c in citations)


def test_parse_citations_without_references() -> None:
    assert parse_citations("Tidak ada rujukan.", [context(1)]) == []


def test_snippet_collapses_whitespace_and_truncates() -> None:
    assert snippet("a\n\n b\tc") == "a b c"
    long = snippet("x " * 200, limit=20)
    assert long.endswith("…")
    assert len(long) == 20


def test_get_chat_model_requires_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "")
    with pytest.raises(MissingLLMKeyError):
        get_chat_model(RAGConfig())


def test_get_chat_model_with_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "sk-test")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")
    model = get_chat_model(RAGConfig())
    assert model.model_name == "gpt-4o-mini"  # type: ignore[attr-defined]


def test_get_chat_model_honours_timeout_and_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_API_KEY", "sk-test")
    model = get_chat_model(RAGConfig(llm_timeout=15, llm_max_retries=3))
    assert model.request_timeout == 15.0  # type: ignore[attr-defined]
    assert model.max_retries == 3


def test_extract_usage_variants() -> None:
    assert extract_usage(FakeMessage("x", {"input_tokens": 10, "output_tokens": 3})) == {
        "prompt_tokens": 10,
        "completion_tokens": 3,
    }
    legacy = FakeMessage("x", response_metadata={"token_usage": {"prompt_tokens": 7}})
    assert extract_usage(legacy) == {"prompt_tokens": 7, "completion_tokens": 0}
    assert extract_usage(FakeMessage("x")) == {"prompt_tokens": 0, "completion_tokens": 0}


def test_message_text_handles_content_blocks() -> None:
    blocks = [
        {"type": "text", "text": "Halo "},
        {"type": "image"},
        {"type": "text", "text": "dunia"},
    ]
    assert message_text(FakeMessage(blocks)) == "Halo dunia"
    assert message_text(FakeMessage("biasa")) == "biasa"


def test_rewrite_query_without_history_skips_llm() -> None:
    llm = FakeLLM()
    assert rewrite_query("Apa itu cuti?", [], llm) == "Apa itu cuti?"
    assert llm.calls == []


def test_rewrite_query_uses_llm() -> None:
    llm = FakeLLM("Bagaimana prosedur cuti akademik?")
    result = rewrite_query("Apa itu?", [("user", "cuti akademik")], llm)
    assert result == "Bagaimana prosedur cuti akademik?"
    assert len(llm.calls) == 1


def test_rewrite_messages_cap_history() -> None:
    history = [(role, f"pesan {i}") for i in range(6) for role in ("user", "assistant")]
    messages = build_rewrite_messages("pertanyaan", history)
    human = str(messages[1].content)
    assert "pesan 5" in human
    assert "pesan 3" in human
    assert "pesan 2" not in human
