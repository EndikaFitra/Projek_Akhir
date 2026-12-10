"""Offline RAG pipeline: retrieve → prompt → generate → citations (TASK-08).

`answer()` is synchronous, `aanswer()` async, and `astream()` yields SSE-shaped events
(``start``, ``token``, ``citations``, ``done``, ``error``) for the API layer. Retrieval
runs through `HybridRetriever` (dense + BM25 + RRF); the prompt version is recorded in
each result so experiment runs can be traced.
"""

import time
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from langchain_core.messages import HumanMessage, SystemMessage

from rag.generation.citation import Citation, parse_citations
from rag.generation.llm import extract_usage, message_text
from rag.generation.prompts import (
    PROMPT_VERSION,
    REFUSAL_ANSWER,
    SYSTEM_PROMPT,
    build_user_prompt,
)
from rag.generation.rewriter import arewrite_query, rewrite_query
from rag.retrieval.hybrid import RetrievalResult, RetrievedChunk

EventName = Literal["start", "token", "citations", "done", "error"]


def serialize_contexts(contexts: Sequence[RetrievedChunk]) -> list[dict[str, Any]]:
    """JSON-serializable retrieval log (persisted as `message_contexts` by the API)."""
    return [
        {
            "chunk_id": chunk.chunk_id,
            "doc_id": chunk.doc_id,
            "text": chunk.text,
            "metadata": dict(chunk.metadata),
            "dense_rank": chunk.dense_rank,
            "bm25_rank": chunk.bm25_rank,
            "rrf_score": chunk.rrf_score,
        }
        for chunk in contexts
    ]


class Retriever(Protocol):
    """What the pipeline needs from a retriever."""

    def search(self, query: str, *, mode: str = "hybrid") -> RetrievalResult:
        """Retrieve chunks for ``query``."""
        ...

    async def asearch(self, query: str, *, mode: str = "hybrid") -> RetrievalResult:
        """Async retrieval (dense and sparse in parallel)."""
        ...


@dataclass(frozen=True)
class StreamEvent:
    """One SSE event emitted by `RAGPipeline.astream`."""

    event: EventName
    data: dict[str, Any]


@dataclass
class RAGResult:
    """Pipeline response (docs/RAG_PIPELINE.md § 9)."""

    answer: str
    citations: list[Citation]
    contexts: list[RetrievedChunk]
    rewritten_query: str | None
    latency_ms: dict[str, int]
    usage: dict[str, int]
    prompt_version: str = PROMPT_VERSION
    chunking_method: str | None = None


class RAGPipeline:
    """Retrieval-augmented generation over one chunking method.

    Args:
        retriever: Hybrid retriever for the chosen method.
        llm: Chat model (`ChatOpenAI` or a test double).
        method: Chunking method name, recorded in results.
        mode: Retrieval mode (``hybrid`` by default; ``dense``/``sparse`` for ablation).
        system_prompt: System prompt (defaults to `v1`).
    """

    def __init__(
        self,
        retriever: Retriever,
        llm: Any,
        *,
        method: str | None = None,
        mode: str = "hybrid",
        system_prompt: str = SYSTEM_PROMPT,
    ) -> None:
        self.retriever = retriever
        self.llm = llm
        self.method = method
        self.mode = mode
        self.system_prompt = system_prompt

    def _prepare(
        self, question: str, history: Sequence[tuple[str, str]] | None, rewrite: bool
    ) -> tuple[str, str | None]:
        if rewrite and history:
            rewritten = rewrite_query(question, history, self.llm)
            return rewritten, rewritten
        return question, None

    async def _aprepare(
        self, question: str, history: Sequence[tuple[str, str]] | None, rewrite: bool
    ) -> tuple[str, str | None]:
        if rewrite and history:
            rewritten = await arewrite_query(question, history, self.llm)
            return rewritten, rewritten
        return question, None

    def _messages(self, contexts: Sequence[RetrievedChunk], query: str) -> list[Any]:
        return [
            SystemMessage(content=self.system_prompt),
            HumanMessage(content=build_user_prompt(contexts, query)),
        ]

    def _result(
        self,
        answer: str,
        contexts: Sequence[RetrievedChunk],
        rewritten: str | None,
        retrieval_ms: int,
        generation_ms: int,
        usage: dict[str, int],
        started: float,
    ) -> RAGResult:
        return RAGResult(
            answer=answer,
            citations=parse_citations(answer, contexts),
            contexts=list(contexts),
            rewritten_query=rewritten,
            latency_ms={
                "retrieval": retrieval_ms,
                "generation": generation_ms,
                "total": round((time.perf_counter() - started) * 1000),
            },
            usage=usage,
            chunking_method=self.method,
        )

    def answer(
        self,
        question: str,
        *,
        history: Sequence[tuple[str, str]] | None = None,
        rewrite: bool = False,
    ) -> RAGResult:
        """Answer ``question`` synchronously.

        Args:
            question: User question.
            history: ``(role, text)`` pairs for multi-turn rewriting (product only).
            rewrite: Rewrite the question with the LLM first (product only; off in
                experiments).
        """
        started = time.perf_counter()
        query, rewritten = self._prepare(question, history, rewrite)

        retr_started = time.perf_counter()
        retrieval = self.retriever.search(query, mode=self.mode)
        retrieval_ms = round((time.perf_counter() - retr_started) * 1000)
        contexts = retrieval.chunks
        if not contexts:
            return self._result(REFUSAL_ANSWER, [], rewritten, retrieval_ms, 0, {}, started)

        gen_started = time.perf_counter()
        response = self.llm.invoke(self._messages(contexts, query))
        generation_ms = round((time.perf_counter() - gen_started) * 1000)
        return self._result(
            message_text(response),
            contexts,
            rewritten,
            retrieval_ms,
            generation_ms,
            extract_usage(response),
            started,
        )

    async def aanswer(
        self,
        question: str,
        *,
        history: Sequence[tuple[str, str]] | None = None,
        rewrite: bool = False,
    ) -> RAGResult:
        """Async `answer` (retrieval and generation are both awaited)."""
        started = time.perf_counter()
        query, rewritten = await self._aprepare(question, history, rewrite)

        retr_started = time.perf_counter()
        retrieval = await self.retriever.asearch(query, mode=self.mode)
        retrieval_ms = round((time.perf_counter() - retr_started) * 1000)
        contexts = retrieval.chunks
        if not contexts:
            return self._result(REFUSAL_ANSWER, [], rewritten, retrieval_ms, 0, {}, started)

        gen_started = time.perf_counter()
        response = await self.llm.ainvoke(self._messages(contexts, query))
        generation_ms = round((time.perf_counter() - gen_started) * 1000)
        return self._result(
            message_text(response),
            contexts,
            rewritten,
            retrieval_ms,
            generation_ms,
            extract_usage(response),
            started,
        )

    async def astream(
        self,
        question: str,
        *,
        history: Sequence[tuple[str, str]] | None = None,
        rewrite: bool = False,
    ) -> AsyncIterator[StreamEvent]:
        """Stream SSE-shaped events for ``question``.

        Yields:
            ``start`` → ``token``* → ``citations`` → ``done``, or a single ``error``.
        """
        started = time.perf_counter()
        try:
            query, rewritten = await self._aprepare(question, history, rewrite)
            retr_started = time.perf_counter()
            retrieval = await self.retriever.asearch(query, mode=self.mode)
            retrieval_ms = round((time.perf_counter() - retr_started) * 1000)
            contexts = retrieval.chunks
            yield StreamEvent(
                "start",
                {
                    "rewritten_query": rewritten,
                    "n_contexts": len(contexts),
                    "contexts": serialize_contexts(contexts),
                },
            )
            if not contexts:
                yield StreamEvent("token", {"delta": REFUSAL_ANSWER})
                yield StreamEvent("citations", {"citations": []})
                yield StreamEvent(
                    "done",
                    {
                        "latency_ms": {
                            "retrieval": retrieval_ms,
                            "generation": 0,
                            "total": round((time.perf_counter() - started) * 1000),
                        },
                        "usage": {},
                    },
                )
                return

            buffer: list[str] = []
            usage: dict[str, int] = {}
            gen_started = time.perf_counter()
            async for chunk in self.llm.astream(self._messages(contexts, query)):
                delta = message_text(chunk)
                if delta:
                    buffer.append(delta)
                    yield StreamEvent("token", {"delta": delta})
                chunk_usage = extract_usage(chunk)
                if any(chunk_usage.values()):
                    usage = chunk_usage
            generation_ms = round((time.perf_counter() - gen_started) * 1000)

            citations = parse_citations("".join(buffer), contexts)
            yield StreamEvent("citations", {"citations": [c.to_dict() for c in citations]})
            yield StreamEvent(
                "done",
                {
                    "latency_ms": {
                        "retrieval": retrieval_ms,
                        "generation": generation_ms,
                        "total": round((time.perf_counter() - started) * 1000),
                    },
                    "usage": usage,
                },
            )
        except Exception as exc:  # surfaced to the client as an SSE error event
            yield StreamEvent("error", {"code": "LLM_ERROR", "message": str(exc)})
