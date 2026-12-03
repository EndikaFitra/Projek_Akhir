"""Default online evaluator: RAGAS Faithfulness + Answer Relevancy with the judge LLM.

The RAGAS import is deferred until a run executes so the API can start without loading
the evaluation stack. When RAGAS (or the judge key) is unavailable the error bubbles up
and the run is stored as ``failed`` with the reason in ``summary.error``.
"""

import math
from typing import Any

from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.services.evaluations import OnlineEvaluator
from app.services.rag_pipeline import rag_config
from rag.embedding.embedder import get_embedder
from rag.generation.llm import get_chat_model


def build_online_evaluator(settings: Settings | None = None) -> OnlineEvaluator:
    """Async evaluator that scores one (question, answer, contexts) triple."""
    cfg = settings or get_settings()

    async def evaluate(*, question: str, answer: str, contexts: list[str]) -> dict[str, float]:
        return await run_in_threadpool(
            _ragas_scores, cfg, question=question, answer=answer, contexts=contexts
        )

    return evaluate


def _ragas_scores(
    settings: Settings, *, question: str, answer: str, contexts: list[str]
) -> dict[str, float]:
    """Run RAGAS synchronously (executed in a worker thread).

    Raises:
        RuntimeError: RAGAS/Judge is not usable (import error, missing API key, ...).
    """
    try:
        from ragas import EvaluationDataset, SingleTurnSample, evaluate
        from ragas.embeddings.base import LangchainEmbeddingsWrapper
        from ragas.llms.base import LangchainLLMWrapper
        from ragas.metrics import Faithfulness, ResponseRelevancy
    except Exception as exc:  # pragma: no cover - depends on the installed RAGAS build
        raise RuntimeError(
            f"RAGAS tidak dapat dimuat ({type(exc).__name__}: {exc}). "
            "Perbaiki dependensi ragas/langchain sebelum evaluasi online."
        ) from exc

    config = rag_config(settings).model_copy(update={"llm_model": settings.EVAL_LLM_MODEL})
    llm = LangchainLLMWrapper(get_chat_model(config))
    embedder = get_embedder(
        config.embedding_model, config.embedding_device, config.embedding_batch_size
    )
    dataset = EvaluationDataset(
        samples=[
            SingleTurnSample(
                user_input=question,
                response=answer,
                retrieved_contexts=list(contexts) or [""],
            )
        ]
    )
    result = evaluate(
        dataset,
        metrics=[Faithfulness(), ResponseRelevancy()],
        llm=llm,
        embeddings=LangchainEmbeddingsWrapper(embedder),
        show_progress=False,
        raise_exceptions=True,
    )
    frame = result.to_pandas()  # type: ignore[union-attr]
    if frame.empty:  # pragma: no cover - RAGAS always returns one row per sample
        return {}
    row = frame.iloc[0]
    scores: dict[str, float] = {}
    for metric in ("faithfulness", "answer_relevancy"):
        if metric in frame.columns:
            value: Any = row[metric]
            if value is not None and not (isinstance(value, float) and math.isnan(value)):
                scores[metric] = round(float(value), 4)
    return scores
