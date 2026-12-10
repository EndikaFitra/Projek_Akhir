"""RAGAS judge setup and per-item scoring (TASK-10).

RAGAS 0.4 exposes the modern metric collections, which require an
instructor-backed LLM and `BaseRagasEmbedding` instances. The judge LLM is
separate from the generator (`EVAL_LLM_MODEL`) but shares the OpenAI-compatible
router; embeddings are the same local ``bge-m3`` model used for retrieval so
the judge stays independent of the chunking method.
"""

from __future__ import annotations

import asyncio
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from openai import AsyncOpenAI
from ragas.embeddings.base import BaseRagasEmbedding
from ragas.llms.base import llm_factory
from ragas.metrics.collections import (
    AnswerCorrectness,
    AnswerRelevancy,
    ContextPrecisionWithReference,
    ContextRecall,
    Faithfulness,
    SemanticSimilarity,
)

from eval.datasets.schema import QuestionItem, QuestionType
from eval.retry import retry_transient
from rag.config import RAGConfig
from rag.embedding.embedder import Embedder, get_embedder

METRIC_NAMES: tuple[str, ...] = (
    "context_precision",
    "context_recall",
    "faithfulness",
    "answer_relevancy",
    "answer_correctness",
    "semantic_similarity",
)

ANSWERABLE_ONLY: frozenset[str] = frozenset({"context_precision", "context_recall", "faithfulness"})

MetricValues = dict[str, float | None]


def _clean(value: Any) -> float | None:
    """Convert a RAGAS score to a finite float, or ``None`` for NaN/missing."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) or math.isinf(number) else number


class MetricScorer(Protocol):
    """Contract used by the runner; the real implementation calls RAGAS."""

    async def score(
        self, item: QuestionItem, answer: str, contexts: Sequence[str]
    ) -> tuple[MetricValues, dict[str, str]]:
        """Return per-metric scores and per-metric error messages."""
        ...


class SentenceTransformerEmbedding(BaseRagasEmbedding):
    """Adapt the shared ``bge-m3`` `Embedder` to RAGAS' modern embedding API."""

    def __init__(self, embedder: Embedder) -> None:
        super().__init__()
        self._embedder = embedder

    def embed_text(self, text: str, **kwargs: Any) -> list[float]:
        """Embed one text (L2-normalized by the underlying embedder)."""
        return self._embedder.embed_query(text)

    async def aembed_text(self, text: str, **kwargs: Any) -> list[float]:
        """Async wrapper delegating to a worker thread."""
        return await asyncio.to_thread(self._embedder.embed_query, text)

    def embed_texts(self, texts: list[str], **kwargs: Any) -> list[list[float]]:
        """Batch embed texts in order."""
        return self._embedder.embed_documents(texts)

    async def aembed_texts(self, texts: list[str], **kwargs: Any) -> list[list[float]]:
        """Async batch embedding via a worker thread."""
        return await asyncio.to_thread(self._embedder.embed_documents, texts)


def build_judge_llm(config: RAGConfig, model: str) -> Any:
    """Create the instructor-backed judge LLM for the OpenAI-compatible router."""
    client = AsyncOpenAI(
        api_key=config.llm_api_key,
        base_url=config.llm_base_url,
        timeout=config.llm_timeout,
        max_retries=config.llm_max_retries,
    )
    return llm_factory(model, provider="openai", client=client, adapter="instructor")


@dataclass
class RagasScorer:
    """Score one response with the six RAGAS metrics from EVALUATION § 4."""

    faithfulness: Any
    context_precision: Any
    context_recall: Any
    answer_relevancy: Any
    answer_correctness: Any
    semantic_similarity: Any

    @classmethod
    def create(
        cls,
        config: RAGConfig,
        judge_model: str,
        *,
        embedder: Embedder | None = None,
    ) -> RagasScorer:
        """Build the judge LLM, embeddings and metric instances."""
        llm = build_judge_llm(config, judge_model)
        embeddings = SentenceTransformerEmbedding(
            embedder
            or get_embedder(
                config.embedding_model, config.embedding_device, config.embedding_batch_size
            )
        )
        return cls(
            faithfulness=Faithfulness(llm=llm),
            context_precision=ContextPrecisionWithReference(llm=llm),
            context_recall=ContextRecall(llm=llm),
            answer_relevancy=AnswerRelevancy(llm=llm, embeddings=embeddings),
            answer_correctness=AnswerCorrectness(llm=llm, embeddings=embeddings),
            semantic_similarity=SemanticSimilarity(embeddings=embeddings),
        )

    async def _value(
        self, name: str, operation: Callable[[], Any], failures: list[str]
    ) -> float | None:
        """Score one metric, retrying transient router failures.

        ``operation`` is a zero-argument factory so each retry issues a fresh
        request instead of re-awaiting a coroutine that already failed.
        """
        try:
            result = await retry_transient(operation)
        except Exception as exc:
            failures.append(f"{name}: {type(exc).__name__}: {exc}")
            return None
        return _clean(getattr(result, "value", result))

    async def score(
        self, item: QuestionItem, answer: str, contexts: Sequence[str]
    ) -> tuple[MetricValues, dict[str, str]]:
        """Score ``answer``; context metrics are skipped for ``unanswerable``."""
        if item.type is QuestionType.UNANSWERABLE:
            return {}, {}

        context_list = list(contexts)
        values: MetricValues = {}
        # Keep failures local: `score` is called concurrently for many items.
        failures: list[str] = []
        values["context_precision"] = await self._value(
            "context_precision",
            lambda: self.context_precision.ascore(
                user_input=item.question,
                reference=item.reference,
                retrieved_contexts=context_list,
            ),
            failures,
        )
        values["context_recall"] = await self._value(
            "context_recall",
            lambda: self.context_recall.ascore(
                user_input=item.question,
                retrieved_contexts=context_list,
                reference=item.reference,
            ),
            failures,
        )
        values["faithfulness"] = await self._value(
            "faithfulness",
            lambda: self.faithfulness.ascore(
                user_input=item.question,
                response=answer,
                retrieved_contexts=context_list,
            ),
            failures,
        )
        values["answer_relevancy"] = await self._value(
            "answer_relevancy",
            lambda: self.answer_relevancy.ascore(user_input=item.question, response=answer),
            failures,
        )
        values["answer_correctness"] = await self._value(
            "answer_correctness",
            lambda: self.answer_correctness.ascore(
                user_input=item.question, response=answer, reference=item.reference
            ),
            failures,
        )
        values["semantic_similarity"] = await self._value(
            "semantic_similarity",
            lambda: self.semantic_similarity.ascore(reference=item.reference, response=answer),
            failures,
        )
        errors = {failure.split(":", 1)[0]: failure for failure in failures}
        return values, errors
