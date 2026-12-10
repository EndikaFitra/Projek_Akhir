"""Import offline experiment summaries and run online RAGAS evaluations."""

import csv
import json
import re
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import ApiError, ConflictError, NotFoundError
from app.models.enums import RunType
from app.models.evaluation import EvaluationRun
from app.repositories import evaluations as repo
from app.repositories import monitoring
from app.services.rag_pipeline import active_method

logger = structlog.get_logger(__name__)

SUMMARY_JSON = "summary.json"
SUMMARY_CSV = "summary.csv"
MANIFEST = "run_manifest.json"
METHOD_COLUMNS = ("method", "methods", "chunking_method", "name")
_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


class OnlineEvaluator(Protocol):
    """Scores one answer with RAGAS metrics (Faithfulness & Answer Relevancy)."""

    async def __call__(
        self, *, question: str, answer: str, contexts: list[str]
    ) -> dict[str, float]:
        """Return metric name → score in [0, 1]."""
        ...


def _number(value: Any) -> float | None:
    """First number in ``value`` (handles ``"0,81 ± 0,02"`` and numeric types)."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = _NUMBER_RE.search(str(value).replace(",", "."))
    return float(match.group()) if match else None


def parse_summary_json(raw: Any) -> dict[str, dict[str, float]]:
    """Normalize a JSON summary into ``{method: {metric: score}}``."""
    if isinstance(raw, Mapping) and isinstance(raw.get("methods"), Mapping):
        raw = raw["methods"]
    if not isinstance(raw, Mapping):
        raise ApiError(422, "INVALID_SUMMARY", "summary.json harus berupa objek")
    summary: dict[str, dict[str, float]] = {}
    for method, metrics in raw.items():
        if not isinstance(metrics, Mapping):
            continue
        clean = {
            str(metric): score
            for metric, value in metrics.items()
            if (score := _number(value)) is not None
        }
        if clean:
            summary[str(method)] = clean
    return summary


def parse_summary_csv(path: Path) -> dict[str, dict[str, float]]:
    """Parse ``summary.csv`` (one row per method, one column per metric)."""
    summary: dict[str, dict[str, float]] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames or []
        method_column = next((name for name in fieldnames if name.lower() in METHOD_COLUMNS), None)
        if method_column is None:
            raise ApiError(
                422,
                "INVALID_SUMMARY",
                "summary.csv harus memiliki kolom method",
                {"columns": fieldnames},
            )
        for row in reader:
            method = (row.get(method_column) or "").strip()
            if not method:
                continue
            clean = {
                column: score
                for column, value in row.items()
                if column != method_column and (score := _number(value)) is not None
            }
            if clean:
                summary[method] = clean
    return summary


def load_summary(directory: Path) -> dict[str, dict[str, float]]:
    """Read ``summary.json`` or ``summary.csv`` from an experiment directory.

    Raises:
        NotFoundError: Neither file exists.
        ApiError: The file cannot be interpreted (422 `INVALID_SUMMARY`).
    """
    json_path = directory / SUMMARY_JSON
    if json_path.is_file():
        try:
            summary = parse_summary_json(json.loads(json_path.read_text(encoding="utf-8")))
        except json.JSONDecodeError as exc:
            raise ApiError(422, "INVALID_SUMMARY", f"summary.json tidak valid: {exc}") from exc
        if not summary:
            raise ApiError(422, "INVALID_SUMMARY", "summary.json tidak berisi skor numerik")
        return summary
    csv_path = directory / SUMMARY_CSV
    if csv_path.is_file():
        summary = parse_summary_csv(csv_path)
        if not summary:
            raise ApiError(422, "INVALID_SUMMARY", "summary.csv tidak berisi skor numerik")
        return summary
    raise NotFoundError("Ringkasan run eksperimen tidak ditemukan")


def _manifest(directory: Path) -> dict[str, Any]:
    path = directory / MANIFEST
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _manifest_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


async def import_summary(
    session: AsyncSession,
    *,
    run_key: str,
    artifacts_dir: Path | None = None,
) -> tuple[EvaluationRun, bool]:
    """Import (or re-import) ``artifacts/experiments/{run_key}`` into the database.

    Returns:
        The run and whether it was created by this call.

    Raises:
        NotFoundError: Unknown experiment folder or missing summary file.
        ConflictError: The key belongs to an online run.
    """
    root = (artifacts_dir or get_settings().ARTIFACTS_DIR) / "experiments"
    directory = (root / run_key).resolve()
    if root.resolve() not in directory.parents or not directory.is_dir():
        raise NotFoundError("Run eksperimen tidak ditemukan")
    summary = load_summary(directory)
    manifest = _manifest(directory)
    now = datetime.now(UTC)
    started_at = _manifest_time(manifest.get("timestamp")) or now
    finished_at = _manifest_time(manifest.get("finished_at")) or now

    existing = await repo.get_run_by_key(session, run_key)
    created = existing is None
    if existing is not None and existing.run_type is RunType.ONLINE:
        raise ConflictError("RUN_KEY_CONFLICT", "run_key milik evaluasi online")
    run = existing or await repo.create_run(
        session,
        run_type=RunType.OFFLINE,
        run_key=run_key,
        methods=sorted(summary),
        started_at=started_at,
    )
    run.methods = sorted(summary)
    run.summary = summary
    run.config = manifest or None
    run.status = "completed"
    run.started_at = started_at
    run.finished_at = finished_at
    await repo.replace_results(
        session,
        run.id,
        [{"method": method, "metrics": metrics} for method, metrics in sorted(summary.items())],
    )
    await session.commit()
    return run, created


def aggregate(results: Sequence[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Mean per method and metric over per-item results."""
    grouped: dict[str, dict[str, list[float]]] = {}
    for item in results:
        method = str(item["method"])
        for metric, value in (item.get("metrics") or {}).items():
            score = _number(value)
            if score is not None:
                grouped.setdefault(method, {}).setdefault(str(metric), []).append(score)
    return {
        method: {
            metric: round(sum(values) / len(values), 4)
            for metric, values in metrics.items()
            if values
        }
        for method, metrics in grouped.items()
    }


async def create_online_run(
    session: AsyncSession, *, sample_size: int, settings: Settings | None = None
) -> EvaluationRun:
    """Create a pending online run for the newest ``sample_size`` answers."""
    cfg = settings or get_settings()
    method = active_method(cfg)
    run_key = f"online-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}"
    run = await repo.create_run(
        session,
        run_type=RunType.ONLINE,
        run_key=run_key,
        methods=[method.value],
        config={"sample_size": sample_size, "judge_model": cfg.EVAL_LLM_MODEL},
        status="pending",
        started_at=datetime.now(UTC),
    )
    await session.commit()
    return run


async def run_online(
    session: AsyncSession,
    *,
    run_id: uuid.UUID,
    evaluator: OnlineEvaluator,
) -> None:
    """Evaluate the sampled answers and store one `evaluation_results` row per message.

    Failures (missing judge key, RAGAS unavailable, provider errors) mark the run as
    ``failed`` with the error message in ``summary``.
    """
    run = await repo.get_run(session, run_id)
    if run is None:  # pragma: no cover - deleted between request and background task
        logger.warning("evaluation.online.missing", run_id=str(run_id))
        return
    run.status = "running"
    await session.commit()

    sample_size = int((run.config or {}).get("sample_size") or 20)
    default_method = run.methods[0] if run.methods else "hierarchical"
    try:
        answers = await repo.recent_answers(session, limit=sample_size)
        results: list[dict[str, Any]] = []
        for answer in answers:
            question = await repo.question_before(session, answer)
            if question is None:
                continue
            contexts = [row.text_snapshot for row in await monitoring.contexts(session, answer.id)]
            metrics = await evaluator(
                question=question.content, answer=answer.content, contexts=contexts
            )
            results.append(
                {
                    "method": answer.chunking_method or default_method,
                    "message_id": answer.id,
                    "metrics": metrics,
                }
            )
        await repo.replace_results(session, run.id, results)
        run.summary = aggregate(results)
        run.status = "completed"
        run.finished_at = datetime.now(UTC)
        await session.commit()
        logger.info("evaluation.online.completed", run_id=str(run_id), n=len(results))
    except Exception as exc:
        await session.rollback()
        failed = await repo.get_run(session, run_id)
        if failed is not None:
            failed.status = "failed"
            failed.summary = {"error": f"{type(exc).__name__}: {exc}"}
            failed.finished_at = datetime.now(UTC)
            await session.commit()
        logger.warning("evaluation.online.failed", run_id=str(run_id), error=repr(exc))
