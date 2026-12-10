"""Tests for `rag.pipeline.RAGPipeline` (fake retriever + fake LLM)."""

import asyncio
from dataclasses import dataclass
from typing import Any

from rag.generation.prompts import PROMPT_VERSION, REFUSAL_ANSWER
from rag.pipeline import RAGPipeline, StreamEvent
from rag.retrieval.hybrid import RetrievalResult, RetrievedChunk


def context(n: int = 1, text: str = "Pasal 25 ayat (2) mahasiswa wajib cuti.") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=f"c{n}",
        doc_id="peraturan-akademik-2024",
        text=text,
        metadata={
            "title": "Peraturan Akademik",
            "heading_path": ["BAB V", "Pasal 25"],
            "bab": "BAB V",
            "pasal": "Pasal 25",
            "ayat": "(2)",
        },
        dense_rank=1,
        bm25_rank=2,
        rrf_score=0.03,
    )


class FakeRetriever:
    def __init__(self, chunks: list[RetrievedChunk]) -> None:
        self.chunks = chunks
        self.queries: list[tuple[str, str]] = []

    def search(self, query: str, *, mode: str = "hybrid") -> RetrievalResult:
        self.queries.append((query, mode))
        return RetrievalResult(
            chunks=list(self.chunks),
            latency_ms={"dense": 10, "sparse": 5, "fuse": 0, "total": 16},
            mode=mode,
        )

    async def asearch(self, query: str, *, mode: str = "hybrid") -> RetrievalResult:
        return self.search(query, mode=mode)


@dataclass
class FakeMessage:
    content: str
    usage_metadata: dict[str, int] | None = None


class FakeLLM:
    def __init__(
        self,
        replies: list[str] | None = None,
        chunks: list[str] | None = None,
        *,
        fail_stream: bool = False,
    ) -> None:
        self.replies = list(replies or ["Cuti diatur pada [1]."])
        self.chunks = list(chunks or ["Cuti diatur ", "pada [1]."])
        self.fail_stream = fail_stream
        self.calls: list[Any] = []

    def invoke(self, messages: Any) -> FakeMessage:
        self.calls.append(messages)
        reply = self.replies.pop(0) if self.replies else "kosong"
        return FakeMessage(reply, {"input_tokens": 40, "output_tokens": 8})

    async def ainvoke(self, messages: Any) -> FakeMessage:
        return self.invoke(messages)

    async def astream(self, messages: Any) -> Any:
        self.calls.append(messages)
        if self.fail_stream:
            raise RuntimeError("provider down")
        for chunk in self.chunks:
            yield FakeMessage(chunk)
        yield FakeMessage("", {"input_tokens": 40, "output_tokens": 8})


def collect(pipeline: RAGPipeline, question: str) -> list[StreamEvent]:
    async def run() -> list[StreamEvent]:
        return [event async for event in pipeline.astream(question)]

    return asyncio.run(run())


def test_answer_maps_citations_and_records_contexts() -> None:
    retriever = FakeRetriever([context(1)])
    llm = FakeLLM(["Menurut [1], mahasiswa wajib cuti."])
    pipeline = RAGPipeline(retriever, llm, method="hierarchical")

    result = pipeline.answer("Bagaimana cuti?")

    assert result.answer == "Menurut [1], mahasiswa wajib cuti."
    assert [c.n for c in result.citations] == [1]
    assert result.contexts == [context(1)]
    assert result.rewritten_query is None
    assert result.prompt_version == PROMPT_VERSION
    assert result.chunking_method == "hierarchical"
    assert set(result.latency_ms) == {"retrieval", "generation", "total"}
    assert result.usage == {"prompt_tokens": 40, "completion_tokens": 8}
    assert retriever.queries == [("Bagaimana cuti?", "hybrid")]


def test_answer_without_contexts_refuses_without_calling_llm() -> None:
    llm = FakeLLM()
    result = RAGPipeline(FakeRetriever([]), llm).answer("Siapa presiden Prancis?")

    assert result.answer == REFUSAL_ANSWER
    assert result.citations == []
    assert result.contexts == []
    assert llm.calls == []


def test_aanswer_matches_answer() -> None:
    pipeline = RAGPipeline(FakeRetriever([context(1)]), FakeLLM(["Jawaban [1].", "Jawaban [1]."]))
    sync = pipeline.answer("q")
    async_result = asyncio.run(pipeline.aanswer("q"))

    assert async_result.answer == sync.answer
    assert [c.to_dict() for c in async_result.citations] == [c.to_dict() for c in sync.citations]


def test_answer_rewrites_query_when_requested() -> None:
    retriever = FakeRetriever([context(1)])
    llm = FakeLLM(["Bagaimana prosedur cuti akademik?", "Jawaban [1]."])
    pipeline = RAGPipeline(retriever, llm)

    result = pipeline.answer(
        "Bagaimana prosedurnya?", history=[("user", "Saya ingin cuti.")], rewrite=True
    )

    assert result.rewritten_query == "Bagaimana prosedur cuti akademik?"
    assert retriever.queries[0][0] == "Bagaimana prosedur cuti akademik?"
    assert len(llm.calls) == 2


def test_astream_event_sequence() -> None:
    pipeline = RAGPipeline(FakeRetriever([context(1)]), FakeLLM(chunks=["Cuti ", "diatur [1]."]))

    events = collect(pipeline, "Bagaimana cuti?")

    assert [e.event for e in events] == ["start", "token", "token", "citations", "done"]
    assert events[0].data["n_contexts"] == 1
    assert events[0].data["contexts"][0]["chunk_id"] == "c1"
    assert events[0].data["contexts"][0]["metadata"]["pasal"] == "Pasal 25"
    tokens = "".join(e.data["delta"] for e in events if e.event == "token")
    assert tokens == "Cuti diatur [1]."
    citations = events[3].data["citations"]
    assert citations[0]["n"] == 1
    assert citations[0]["chunk_id"] == "c1"
    assert set(events[4].data["latency_ms"]) == {"retrieval", "generation", "total"}
    assert events[4].data["usage"] == {"prompt_tokens": 40, "completion_tokens": 8}


def test_astream_without_contexts_refuses() -> None:
    events = collect(RAGPipeline(FakeRetriever([]), FakeLLM()), "Siapa presiden Prancis?")

    assert [e.event for e in events] == ["start", "token", "citations", "done"]
    assert events[1].data["delta"] == REFUSAL_ANSWER
    assert events[2].data["citations"] == []


def test_astream_reports_llm_errors() -> None:
    pipeline = RAGPipeline(FakeRetriever([context(1)]), FakeLLM(fail_stream=True))

    events = collect(pipeline, "q")

    assert [e.event for e in events] == ["start", "error"]
    assert events[1].data["code"] == "LLM_ERROR"
    assert "provider down" in events[1].data["message"]
