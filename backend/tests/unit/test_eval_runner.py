"""Tests for the experiment runner and judge cache (TASK-10)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from eval.cache import JudgeCache, cache_key
from eval.datasets.schema import QuestionItem, QuestionType, Split
from eval.metrics import is_refusal, retrieval_metrics, token_f1
from eval.runner import (
    run_generation,
    run_judging,
    summarize,
    wide_summary,
    write_scores,
    write_summary_md,
)
from eval.testset import filter_split, load_documents
from eval.testset import testset_digest as file_digest
from rag.generation.prompts import REFUSAL_ANSWER
from rag.pipeline import RAGResult
from rag.retrieval.hybrid import RetrievedChunk

BODY = (
    "Mahasiswa yang akan mengajukan cuti akademik wajib mengisi formulir dan "
    "menyerahkannya ke bagian akademik sebelum batas waktu yang ditetapkan."
)


class FakePipeline:
    def __init__(self, answer: str = "Jawaban uji yang cukup panjang.") -> None:
        self.answer = answer
        self.calls = 0

    async def aanswer(
        self,
        question: str,
        *,
        history: list[tuple[str, str]] | None = None,
        rewrite: bool = False,
    ) -> RAGResult:
        self.calls += 1
        chunk = RetrievedChunk(
            chunk_id="c1",
            doc_id="doc",
            text=BODY,
            metadata={},
            dense_rank=1,
            bm25_rank=1,
            rrf_score=0.5,
        )
        return RAGResult(
            answer=self.answer,
            citations=[],
            contexts=[chunk],
            rewritten_query=None,
            latency_ms={"retrieval": 1, "generation": 2, "total": 3},
            usage={"prompt_tokens": 10, "completion_tokens": 5},
        )


class FakeScorer:
    def __init__(self, values: dict[str, float], errors: dict[str, str] | None = None) -> None:
        self.values = values
        self.errors = errors or {}
        self.calls = 0

    async def score(
        self, item: QuestionItem, answer: str, contexts: list[str]
    ) -> tuple[dict[str, float], dict[str, str]]:
        self.calls += 1
        return dict(self.values), dict(self.errors)


def _item(
    item_id: str = "Q001",
    kind: QuestionType = QuestionType.FACTUAL,
    *,
    split: Split = Split.DEV,
) -> QuestionItem:
    return QuestionItem(
        id=item_id,
        split=split,
        type=kind,
        question="Bagaimana prosedur pengajuan cuti akademik di PENS?",
        reference="Mengisi formulir dan menyerahkan ke bagian akademik.",
        reference_contexts=[] if kind is QuestionType.UNANSWERABLE else [BODY],
        source_docs=[] if kind is QuestionType.UNANSWERABLE else ["peraturan-akademik-2024"],
        source_pasal=[] if kind is QuestionType.UNANSWERABLE else ["Pasal 1"],
        validated=True,
    )


def test_token_f1_and_retrieval_metrics() -> None:
    assert token_f1("cuti akademik wajib", "cuti akademik wajib") == pytest.approx(1.0)
    assert token_f1("", "apa saja") == 0.0
    exact = retrieval_metrics([BODY, "teks lain"], [BODY])
    assert exact == {"hit_at_5": 1.0, "mrr": 1.0}
    ranked = retrieval_metrics(["teks lain", BODY], [BODY])
    assert ranked["hit_at_5"] == 1.0
    assert ranked["mrr"] == pytest.approx(0.5)
    assert retrieval_metrics(["teks lain"], [BODY]) == {"hit_at_5": 0.0, "mrr": 0.0}


def test_is_refusal_matches_canonical_text() -> None:
    assert is_refusal(REFUSAL_ANSWER)
    assert is_refusal("Maaf, informasi tersebut TIDAK DITEMUKAN dalam dokumen peraturan.")
    assert not is_refusal("Cuti diajukan melalui bagian akademik.")


async def test_run_generation_resumes_without_new_calls(tmp_path: Path) -> None:
    items = [_item("Q001"), _item("Q002")]
    path = tmp_path / "responses.jsonl"
    pipeline = FakePipeline()

    first = await run_generation(
        method="recursive", items=items, pipeline=pipeline, path=path, concurrency=2
    )
    assert len(first) == 2
    assert pipeline.calls == 2
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2

    second = await run_generation(
        method="recursive", items=items, pipeline=pipeline, path=path, concurrency=2
    )
    assert len(second) == 2
    assert pipeline.calls == 2

    await run_generation(
        method="recursive", items=items, pipeline=pipeline, path=path, concurrency=2, force=True
    )
    assert pipeline.calls == 4


async def test_run_judging_reuses_cache_and_scores_refusal(tmp_path: Path) -> None:
    factual = _item("Q001")
    unanswerable = _item("Q002", QuestionType.UNANSWERABLE)
    items = [factual, unanswerable]
    path = tmp_path / "responses.jsonl"
    pipeline = FakePipeline(answer=REFUSAL_ANSWER)
    responses = await run_generation(method="recursive", items=items, pipeline=pipeline, path=path)

    cache_path = tmp_path / "judge_cache.jsonl"
    scorer = FakeScorer(
        {
            "context_precision": 1.0,
            "context_recall": 0.8,
            "faithfulness": 0.9,
            "answer_relevancy": 0.7,
            "answer_correctness": 0.6,
            "semantic_similarity": 0.5,
        }
    )
    rows = await run_judging(
        method="recursive",
        items=items,
        responses=responses,
        scorer=scorer,
        cache=JudgeCache(cache_path),
        judge_model="judge-test",
    )
    assert scorer.calls == 1
    by_id = {row["id"]: row for row in rows}
    assert by_id["Q001"]["faithfulness"] == pytest.approx(0.9)
    assert by_id["Q001"]["hit_at_5"] == 1.0
    assert by_id["Q002"]["refusal_correct"] == 1.0
    assert by_id["Q002"]["faithfulness"] is None

    second_scorer = FakeScorer({"faithfulness": 0.0})
    second_rows = await run_judging(
        method="recursive",
        items=items,
        responses=responses,
        scorer=second_scorer,
        cache=JudgeCache(cache_path),
        judge_model="judge-test",
    )
    assert second_scorer.calls == 0
    assert {row["id"]: row for row in second_rows}["Q001"]["faithfulness"] == pytest.approx(0.9)


async def test_run_judging_retries_metrics_that_failed(tmp_path: Path) -> None:
    item = _item("Q001")
    path = tmp_path / "responses.jsonl"
    pipeline = FakePipeline()
    responses = await run_generation(method="recursive", items=[item], pipeline=pipeline, path=path)
    cache_path = tmp_path / "judge_cache.jsonl"
    values = {
        "context_precision": 1.0,
        "context_recall": 1.0,
        "faithfulness": 1.0,
        "answer_relevancy": 1.0,
        "answer_correctness": 1.0,
        "semantic_similarity": 1.0,
    }
    failing = FakeScorer(values, errors={"faithfulness": "faithfulness: TimeoutError: boo"})
    await run_judging(
        method="recursive",
        items=[item],
        responses=responses,
        scorer=failing,
        cache=JudgeCache(cache_path),
        judge_model="judge-test",
    )
    retry = FakeScorer(values)
    await run_judging(
        method="recursive",
        items=[item],
        responses=responses,
        scorer=retry,
        cache=JudgeCache(cache_path),
        judge_model="judge-test",
    )
    assert retry.calls == 1


def test_cache_key_changes_with_answer() -> None:
    base = {
        "metric": "faithfulness",
        "model": "judge",
        "method": "recursive",
        "item_id": "Q001",
        "question": "Pertanyaan?",
        "contexts": ["konteks"],
        "reference": "jawaban acuan",
    }
    first = cache_key(**base, answer="jawaban satu")
    second = cache_key(**base, answer="jawaban dua")
    assert first != second
    assert first == cache_key(**base, answer="jawaban satu")


def test_summary_and_report_files(tmp_path: Path) -> None:
    rows: list[dict[str, Any]] = [
        {
            "id": "Q001",
            "type": "factual",
            "split": "dev",
            "context_precision": 1.0,
            "context_recall": 0.5,
            "faithfulness": 0.9,
            "answer_relevancy": 0.8,
            "answer_correctness": 0.7,
            "semantic_similarity": 0.6,
            "hit_at_5": 1.0,
            "mrr": 1.0,
            "refusal_correct": None,
            "latency_retrieval_ms": 1,
            "latency_generation_ms": 2,
            "latency_total_ms": 3,
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "metric_errors": {},
        },
        {
            "id": "Q002",
            "type": "unanswerable",
            "split": "dev",
            "context_precision": None,
            "context_recall": None,
            "faithfulness": None,
            "answer_relevancy": None,
            "answer_correctness": None,
            "semantic_similarity": None,
            "hit_at_5": 0.0,
            "mrr": 0.0,
            "refusal_correct": 1.0,
            "latency_retrieval_ms": 1,
            "latency_generation_ms": 2,
            "latency_total_ms": 3,
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "metric_errors": {},
        },
    ]
    summary = summarize("recursive", rows)
    assert summary["metrics"]["faithfulness"]["mean"] == pytest.approx(0.9)
    assert summary["n_unanswerable"] == 1
    assert summary["refusal_rate"] == pytest.approx(1.0)

    csv_path = tmp_path / "scores.csv"
    write_scores(csv_path, rows)
    assert "faithfulness" in csv_path.read_text(encoding="utf-8")

    md_path = tmp_path / "summary.md"
    write_summary_md(md_path, [summary])
    assert "recursive" in md_path.read_text(encoding="utf-8")


def test_wide_summary_matches_admin_import_shape() -> None:
    """`summary.json` must satisfy app.services.evaluations.parse_summary_json."""
    rows: list[dict[str, Any]] = [
        {
            "id": "Q001",
            "type": "factual",
            "split": "test",
            "context_precision": 0.8,
            "context_recall": 0.6,
            "faithfulness": 0.9,
            "answer_relevancy": 0.7,
            "answer_correctness": 0.5,
            "semantic_similarity": 0.4,
            "hit_at_5": 1.0,
            "mrr": 0.5,
            "refusal_correct": None,
            "latency_retrieval_ms": 1,
            "latency_generation_ms": 2,
            "latency_total_ms": 3,
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "metric_errors": {},
        },
        {
            "id": "Q002",
            "type": "unanswerable",
            "split": "test",
            "context_precision": None,
            "context_recall": None,
            "faithfulness": None,
            "answer_relevancy": None,
            "answer_correctness": None,
            "semantic_similarity": None,
            "hit_at_5": 0.0,
            "mrr": 0.0,
            "refusal_correct": 1.0,
            "latency_retrieval_ms": 1,
            "latency_generation_ms": 2,
            "latency_total_ms": 3,
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "metric_errors": {},
        },
    ]
    table = wide_summary([summarize("recursive", rows)])

    assert table["recursive"]["faithfulness"] == pytest.approx(0.9)
    assert table["recursive"]["refusal_rate"] == pytest.approx(1.0)
    assert table["recursive"]["hit_at_5"] == pytest.approx(1.0)
    # The admin parser only accepts numbers, so every value must be a float.
    assert all(isinstance(value, float) for value in table["recursive"].values())


def test_load_testset_requires_validated_items(tmp_path: Path) -> None:
    path = tmp_path / "testset.jsonl"
    valid = _item("Q001")
    path.write_text(valid.model_dump_json() + "\n", encoding="utf-8")
    items = load_documents(path)
    assert [item.id for item in items] == ["Q001"]
    assert file_digest(path) == file_digest(path)
    assert filter_split(items, "all") == items

    invalid = valid.model_copy(update={"validated": False})
    path.write_text(invalid.model_dump_json() + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_documents(path)


def test_load_testset_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_documents(tmp_path / "nope.jsonl")


def test_unknown_split_raises() -> None:
    items = [_item("Q001")]
    with pytest.raises(ValueError):
        filter_split(items, "test")
