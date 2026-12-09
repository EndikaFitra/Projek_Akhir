"""Response generation, judging and aggregation for one or more methods (TASK-10).

The runner is deliberately split from the CLI so unit tests can inject fake
pipelines and scorers. All writes are append-only JSONL/CSV, which makes a run
resumable: existing responses and cached judge scores are reused verbatim.
"""

from __future__ import annotations

import asyncio
import csv
import json
import time
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, Protocol

from eval.cache import JudgeCache, cache_key
from eval.datasets.schema import QuestionItem, QuestionType
from eval.judge import METRIC_NAMES, MetricScorer
from eval.metrics import is_refusal, mean_std, percentile, retrieval_metrics
from eval.retry import retry_transient
from rag.pipeline import RAGResult, serialize_contexts

ResponseRecord = dict[str, Any]
ScoreRow = dict[str, Any]

SCORE_COLUMNS: tuple[str, ...] = (
    "id",
    "type",
    "split",
    *METRIC_NAMES,
    "hit_at_5",
    "mrr",
    "refusal_correct",
    "latency_retrieval_ms",
    "latency_generation_ms",
    "latency_total_ms",
    "prompt_tokens",
    "completion_tokens",
    "metric_errors",
)


class Answerer(Protocol):
    """Minimal pipeline surface used by the runner."""

    async def aanswer(
        self,
        question: str,
        *,
        history: Sequence[tuple[str, str]] | None = None,
        rewrite: bool = False,
    ) -> RAGResult:
        """Answer one question asynchronously."""
        ...


def read_jsonl(path: Path) -> list[ResponseRecord]:
    """Read a JSONL file into a list (empty when absent)."""
    if not path.is_file():
        return []
    records: list[ResponseRecord] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            parsed: Any = json.loads(line)
            if isinstance(parsed, dict):
                records.append(parsed)
    return records


def load_responses(path: Path) -> dict[str, ResponseRecord]:
    """Latest record per item id (later lines win)."""
    latest: dict[str, ResponseRecord] = {}
    for record in read_jsonl(path):
        item_id = record.get("id")
        if isinstance(item_id, str):
            latest[item_id] = record
    return latest


def usable_responses(path: Path) -> dict[str, ResponseRecord]:
    """Responses without a generation error."""
    return {
        item_id: record
        for item_id, record in load_responses(path).items()
        if not record.get("error")
    }


def append_record(path: Path, record: ResponseRecord) -> None:
    """Append one JSON line, creating the parent directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _response_record(item: QuestionItem, result: RAGResult) -> ResponseRecord:
    return {
        "id": item.id,
        "split": item.split.value,
        "type": item.type.value,
        "question": item.question,
        "reference": item.reference,
        "reference_contexts": list(item.reference_contexts),
        "source_docs": list(item.source_docs),
        "answer": result.answer,
        "contexts": serialize_contexts(result.contexts),
        "latency_ms": dict(result.latency_ms),
        "usage": dict(result.usage),
        "prompt_version": result.prompt_version,
        "chunking_method": result.chunking_method,
    }


async def run_generation(
    *,
    method: str,
    items: Sequence[QuestionItem],
    pipeline: Answerer,
    path: Path,
    concurrency: int = 4,
    force: bool = False,
    progress: Any | None = None,
) -> dict[str, ResponseRecord]:
    """Generate missing responses for ``items`` and append them to ``path``.

    Existing successful responses are reused unless ``force`` is set; failed
    records are retried. Returns the usable response per item id.
    """
    existing = {} if force else usable_responses(path)
    pending = [item for item in items if item.id not in existing]
    semaphore = asyncio.Semaphore(max(1, concurrency))
    lock = asyncio.Lock()

    async def generate(item: QuestionItem) -> None:
        async with semaphore:
            try:
                result = await retry_transient(lambda: pipeline.aanswer(item.question))
                record = _response_record(item, result)
            except Exception as exc:
                record = {
                    "id": item.id,
                    "type": item.type.value,
                    "split": item.split.value,
                    "question": item.question,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            async with lock:
                append_record(path, record)
            if progress is not None:
                progress(method, item.id, "error" in record)

    if pending:
        await asyncio.gather(*(generate(item) for item in pending))
    latest = usable_responses(path)
    return {item.id: latest[item.id] for item in items if item.id in latest}


def _score_row(
    item: QuestionItem,
    record: ResponseRecord,
    values: dict[str, float | None],
    errors: dict[str, str],
) -> ScoreRow:
    contexts = [str(context.get("text", "")) for context in record.get("contexts", [])]
    retrieval = retrieval_metrics(contexts, item.reference_contexts)
    latency = record.get("latency_ms") or {}
    usage = record.get("usage") or {}
    answer = str(record.get("answer", ""))
    row: ScoreRow = {
        "id": item.id,
        "type": item.type.value,
        "split": item.split.value,
        **{name: values.get(name) for name in METRIC_NAMES},
        "hit_at_5": retrieval["hit_at_5"],
        "mrr": retrieval["mrr"],
        "refusal_correct": (
            (1.0 if is_refusal(answer) else 0.0) if item.type is QuestionType.UNANSWERABLE else None
        ),
        "latency_retrieval_ms": int(latency.get("retrieval", 0)),
        "latency_generation_ms": int(latency.get("generation", 0)),
        "latency_total_ms": int(latency.get("total", 0)),
        "prompt_tokens": int(usage.get("prompt_tokens", 0)),
        "completion_tokens": int(usage.get("completion_tokens", 0)),
        "metric_errors": errors,
    }
    return row


async def run_judging(
    *,
    method: str,
    items: Sequence[QuestionItem],
    responses: dict[str, ResponseRecord],
    scorer: MetricScorer | None,
    cache: JudgeCache,
    judge_model: str,
    concurrency: int = 4,
    progress: Any | None = None,
) -> list[ScoreRow]:
    """Score every response, reusing cached metric values when present.

    ``scorer=None`` computes only retrieval/refusal metrics (``--no-judge``).
    """
    semaphore = asyncio.Semaphore(max(1, concurrency))

    async def score_one(item: QuestionItem) -> ScoreRow | None:
        record = responses.get(item.id)
        if record is None:
            return None
        answer = str(record.get("answer", ""))
        contexts = [str(context.get("text", "")) for context in record.get("contexts", [])]
        values: dict[str, float | None] = {name: None for name in METRIC_NAMES}
        errors: dict[str, str] = {}

        if scorer is not None and item.type is not QuestionType.UNANSWERABLE:
            keys = {
                name: cache_key(
                    metric=name,
                    model=judge_model,
                    method=method,
                    item_id=item.id,
                    question=item.question,
                    answer=answer,
                    contexts=contexts,
                    reference=item.reference,
                )
                for name in METRIC_NAMES
            }
            async with semaphore:
                if all(cache.has(key) for key in keys.values()):
                    values = {name: cache.get(key) for name, key in keys.items()}
                else:
                    values, errors = await scorer.score(item, answer, contexts)
                    if progress is not None:
                        progress(method, item.id, bool(errors))
                    for name, key in keys.items():
                        # Do not cache a transient judge failure; a later run
                        # should retry that metric instead of trusting None.
                        if name in errors:
                            continue
                        cache.put(
                            key,
                            values.get(name),
                            metric=name,
                            method=method,
                            item_id=item.id,
                        )

        return _score_row(item, record, values, errors)

    rows = await asyncio.gather(*(score_one(item) for item in items))
    return sorted((row for row in rows if row is not None), key=lambda row: row["id"])


def write_scores(path: Path, rows: Sequence[ScoreRow]) -> None:
    """Write per-question scores as CSV (metric errors flattened to JSON)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(SCORE_COLUMNS))
        writer.writeheader()
        for row in rows:
            rendered = dict(row)
            rendered["metric_errors"] = json.dumps(
                row.get("metric_errors") or {}, ensure_ascii=False
            )
            writer.writerow(rendered)


_NUMERIC_SCORE_COLUMNS: frozenset[str] = frozenset(SCORE_COLUMNS) - {
    "id",
    "type",
    "split",
    "metric_errors",
}


def _parse_score_value(value: str | None) -> float | None:
    if value is None or value.strip() in {"", "None", "null"}:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def read_scores(path: Path) -> list[ScoreRow]:
    """Read a per-question score CSV, restoring numeric and error columns."""
    if not path.is_file():
        return []
    rows: list[ScoreRow] = []
    with path.open(encoding="utf-8", newline="") as handle:
        for raw in csv.DictReader(handle):
            row: ScoreRow = {}
            for key, value in raw.items():
                if key in _NUMERIC_SCORE_COLUMNS:
                    row[key] = _parse_score_value(value)
                elif key == "metric_errors":
                    parsed: Any = json.loads(value) if value else {}
                    row[key] = parsed if isinstance(parsed, dict) else {}
                else:
                    row[key] = value
            rows.append(row)
    return rows


def _metric_values(rows: Iterable[ScoreRow], metric: str) -> list[float]:
    values: list[float] = []
    for row in rows:
        value = row.get(metric)
        if isinstance(value, (int, float)):
            values.append(float(value))
    return values


def summarize(method: str, rows: Sequence[ScoreRow]) -> dict[str, Any]:
    """Aggregate scores: overall 6 metrics, per type, refusal and latency."""
    answerable = [row for row in rows if row.get("type") != QuestionType.UNANSWERABLE.value]
    unanswerable = [row for row in rows if row.get("type") == QuestionType.UNANSWERABLE.value]

    metrics: dict[str, dict[str, Any]] = {}
    for name in METRIC_NAMES:
        mean, std, count = mean_std(_metric_values(answerable, name))
        metrics[name] = {"mean": mean, "std": std, "n": count}

    per_type: dict[str, dict[str, Any]] = {}
    for kind in sorted({str(row.get("type")) for row in answerable}):
        subset = [row for row in answerable if row.get("type") == kind]
        per_type[kind] = {name: mean_std(_metric_values(subset, name))[0] for name in METRIC_NAMES}
        per_type[kind]["n"] = len(subset)

    latencies = [float(row.get("latency_total_ms", 0)) for row in rows]
    hits = _metric_values(answerable, "hit_at_5")
    mrr = _metric_values(answerable, "mrr")
    refusals = _metric_values(unanswerable, "refusal_correct")

    return {
        "method": method,
        "n_items": len(rows),
        "n_answerable": len(answerable),
        "n_unanswerable": len(unanswerable),
        "metrics": metrics,
        "per_type": per_type,
        "retrieval": {
            "hit_at_5": mean_std(hits)[0],
            "mrr": mean_std(mrr)[0],
            "n": len(hits),
        },
        "refusal_rate": mean_std(refusals)[0],
        "latency_ms": {
            "mean": mean_std(latencies)[0],
            "p95": percentile(latencies, 0.95),
        },
    }


def summary_table(summaries: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flatten per-method summaries for ``summary.csv``."""
    rows: list[dict[str, Any]] = []
    for summary in summaries:
        method = str(summary["method"])
        for name in METRIC_NAMES:
            metric = summary["metrics"][name]
            rows.append(
                {
                    "method": method,
                    "metric": name,
                    "mean": metric["mean"],
                    "std": metric["std"],
                    "n": metric["n"],
                }
            )
        rows.append(
            {
                "method": method,
                "metric": "hit_at_5",
                "mean": summary["retrieval"]["hit_at_5"],
                "std": None,
                "n": summary["retrieval"]["n"],
            }
        )
        rows.append(
            {
                "method": method,
                "metric": "mrr",
                "mean": summary["retrieval"]["mrr"],
                "std": None,
                "n": summary["retrieval"]["n"],
            }
        )
        rows.append(
            {
                "method": method,
                "metric": "refusal_rate",
                "mean": summary["refusal_rate"],
                "std": None,
                "n": summary["n_unanswerable"],
            }
        )
    return rows


def write_summary(path: Path, summary: dict[str, Any]) -> None:
    """Write one method's JSON summary."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def wide_summary(summaries: Sequence[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Wide ``{method: {metric: mean}}`` table for the admin evaluation UI.

    This is the shape ``app.services.evaluations.load_summary`` reads from
    ``artifacts/experiments/{run}/summary.json`` (TASK-25 import).
    """
    table: dict[str, dict[str, float]] = {}
    for summary in summaries:
        method = str(summary["method"])
        scores: dict[str, float] = {}
        for name in METRIC_NAMES:
            mean = summary["metrics"].get(name, {}).get("mean")
            if mean is not None:
                scores[name] = float(mean)
        for key, value in (
            ("hit_at_5", summary["retrieval"].get("hit_at_5")),
            ("mrr", summary["retrieval"].get("mrr")),
            ("refusal_rate", summary.get("refusal_rate")),
        ):
            if value is not None:
                scores[key] = float(value)
        table[method] = scores
    return table


def write_summary_csv(path: Path, summaries: Sequence[dict[str, Any]]) -> None:
    """Write the long-form summary table."""
    rows = summary_table(summaries)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["method", "metric", "mean", "std", "n"])
        writer.writeheader()
        writer.writerows(rows)


def _fmt(value: float | None) -> str:
    return "—" if value is None else f"{value:.3f}"


def write_summary_md(path: Path, summaries: Sequence[dict[str, Any]]) -> None:
    """Write a markdown summary (TASK-12 extends this with statistics)."""
    lines = [
        "# Ringkasan Eksperimen",
        "",
        "Skor rata-rata pada item answerable; `refusal_rate` dihitung terpisah",
        "untuk item `unanswerable`.",
        "",
        "| Metode | " + " | ".join(METRIC_NAMES) + " | Hit@5 | MRR | Refusal | n |",
        "|---|" + "---:|" * (len(METRIC_NAMES) + 4),
    ]
    for summary in summaries:
        metrics = [_fmt(summary["metrics"][name]["mean"]) for name in METRIC_NAMES]
        lines.append(
            f"| `{summary['method']}` | "
            + " | ".join(metrics)
            + f" | {_fmt(summary['retrieval']['hit_at_5'])}"
            + f" | {_fmt(summary['retrieval']['mrr'])}"
            + f" | {_fmt(summary['refusal_rate'])}"
            + f" | {summary['n_items']} |"
        )
    lines.extend(["", "## Rincian per Tipe", ""])
    for summary in summaries:
        lines.append(f"### `{summary['method']}`")
        lines.append("")
        lines.append("| Tipe | n | " + " | ".join(METRIC_NAMES) + " |")
        lines.append("|---|---:|" + "---:|" * len(METRIC_NAMES))
        for kind, values in summary["per_type"].items():
            cells = [_fmt(values.get(name)) for name in METRIC_NAMES]
            lines.append(f"| `{kind}` | {values['n']} | " + " | ".join(cells) + " |")
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def now_seconds() -> float:
    """Monotonic seconds, exposed for CLI timing."""
    return time.perf_counter()
