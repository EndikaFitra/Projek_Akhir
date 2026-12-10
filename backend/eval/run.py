"""Experiment runner CLI: responses, RAGAS metrics and manifests (TASK-10).

Usage::

    cd backend
    uv run python -m eval.run --split dev --methods recursive,hierarchical,semantic

The runner validates that the corpus, test set and every controlled parameter
match across methods, generates responses with the *same* retrieval/generation
settings, scores them with a separate judge LLM, and writes everything under
``artifacts/experiments/{run_id}/``. Re-running the same command resumes from
the existing responses and judge cache without duplicate LLM calls.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import subprocess
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

from eval.cache import CACHE_FILENAME, JudgeCache
from eval.datasets.schema import QuestionItem
from eval.judge import METRIC_NAMES, RagasScorer
from eval.runner import (
    ScoreRow,
    run_generation,
    run_judging,
    summarize,
    wide_summary,
    write_scores,
    write_summary,
    write_summary_csv,
    write_summary_md,
)
from eval.testset import (
    DEFAULT_TESTSET,
    chunk_records,
    corpus_digest,
    filter_split,
    load_documents,
    read_json,
    testset_digest,
)
from rag.chunking import registry
from rag.config import RAGConfig
from rag.env import load_env
from rag.generation.llm import get_chat_model
from rag.generation.prompts import PROMPT_VERSION
from rag.pipeline import RAGPipeline
from rag.retrieval.hybrid import MODES, HybridRetriever

PACKAGES = ("ragas", "langchain-core", "langchain-openai", "sentence-transformers", "openai")


@dataclass(frozen=True)
class RunPaths:
    """Files owned by one experiment run."""

    run_dir: Path
    cache: Path
    config: Path
    manifest: Path
    summary_csv: Path
    summary_json: Path
    summary_md: Path

    @classmethod
    def build(cls, artifacts_dir: Path, run_id: str) -> RunPaths:
        """Resolve every path under ``artifacts/experiments/{run_id}``."""
        run_dir = artifacts_dir / "experiments" / run_id
        return cls(
            run_dir=run_dir,
            cache=run_dir / CACHE_FILENAME,
            config=run_dir / "config.json",
            manifest=run_dir / "run_manifest.json",
            summary_csv=run_dir / "summary.csv",
            summary_json=run_dir / "summary.json",
            summary_md=run_dir / "summary.md",
        )

    def responses(self, method: str) -> Path:
        """JSONL with generated answers for ``method``."""
        return self.run_dir / f"responses_{method}.jsonl"

    def scores(self, method: str) -> Path:
        """Per-question CSV for ``method``."""
        return self.run_dir / f"scores_{method}.csv"

    def summary(self, method: str) -> Path:
        """Per-method JSON summary."""
        return self.run_dir / f"summary_{method}.json"


def _git_commit(repo_root: Path) -> str:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return completed.stdout.strip() or "unknown"


def _package_versions() -> dict[str, str]:
    versions: dict[str, str] = {}
    for name in PACKAGES:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = "unknown"
    return versions


def controlled_config(
    *,
    config: RAGConfig,
    items: Sequence[QuestionItem],
    methods: Sequence[str],
    split: str,
    testset: Path,
    mode: str,
    judge_model: str,
) -> dict[str, Any]:
    """Record every variable that must stay identical for a fair comparison."""
    records = chunk_records(config.artifacts_dir)
    chunk_manifest = read_json(config.artifacts_dir / "chunks" / "manifest.json")
    return {
        "testset": {
            "path": str(testset),
            "sha256": testset_digest(testset),
            "n_items": len(items),
            "split": split,
        },
        "corpus_digest": corpus_digest(config.artifacts_dir),
        "chunking": {
            method: {
                "sha256": records.get(method, {}).get("sha256"),
                "n_chunks": records.get(method, {}).get("n_chunks"),
                "params": chunk_manifest.get("params", {}),
            }
            for method in methods
        },
        "embedding": {
            "model": config.embedding_model,
            "device": config.embedding_device,
            "batch_size": config.embedding_batch_size,
        },
        "retrieval": {
            "mode": mode,
            "top_k_dense": config.retrieval_top_k_dense,
            "top_k_sparse": config.retrieval_top_k_sparse,
            "final_k": config.retrieval_final_k,
            "rrf_k": config.rrf_k,
        },
        "generation": {
            "model": config.llm_model,
            "temperature": config.llm_temperature,
            "seed": config.llm_seed,
            "prompt_version": PROMPT_VERSION,
        },
        "judge": {
            "model": judge_model,
            "metrics": list(METRIC_NAMES),
            "embedding": config.embedding_model,
        },
        "methods": list(methods),
    }


def _differences(left: dict[str, Any], right: dict[str, Any]) -> list[str]:
    keys = sorted(set(left) | set(right))
    return [
        f"{key}: {json.dumps(left.get(key), sort_keys=True)} != "
        f"{json.dumps(right.get(key), sort_keys=True)}"
        for key in keys
        if left.get(key) != right.get(key)
    ]


def ensure_artifacts(config: RAGConfig, method: str) -> None:
    """Fail early with an actionable message when a method is not ready."""
    chunks = config.chunks_dir / f"{method}.jsonl"
    bm25 = config.bm25_dir / f"{method}.pkl"
    missing = [path for path in (chunks, bm25) if not path.is_file()]
    if missing:
        names = ", ".join(str(path) for path in missing)
        raise FileNotFoundError(
            f"artefak {method} belum lengkap ({names}); jalankan `rag.cli chunk` "
            f"dan `rag.cli index --method {method}` dulu"
        )


def _progress(label: str) -> Any:
    counter = {"n": 0}

    def report(method: str, item_id: str, failed: bool) -> None:
        counter["n"] += 1
        if failed or counter["n"] % 10 == 0:
            status = "ERROR" if failed else "ok"
            print(f"  [{label} {method}] {counter['n']} item {item_id} {status}", flush=True)

    return report


def _manifest(
    *,
    run_id: str,
    config: RAGConfig,
    params: dict[str, Any],
    methods: Sequence[str],
    per_method: dict[str, dict[str, Any]],
    started: float,
    status: str,
) -> dict[str, Any]:
    finished = datetime.now(UTC)
    return {
        "run_id": run_id,
        "created_at": finished.isoformat(timespec="seconds"),
        "timestamp": finished.isoformat(timespec="seconds"),
        "finished_at": finished.isoformat(timespec="seconds"),
        "status": status,
        "git_commit": _git_commit(config.repo_root),
        "packages": _package_versions(),
        "python": platform.python_version(),
        "config": params,
        "methods": [
            {"method": method, **per_method.get(method, {"status": "not-run"})}
            for method in methods
        ],
        "seconds": round(time.perf_counter() - started, 1),
    }


async def execute(args: argparse.Namespace) -> int:
    config = RAGConfig()
    testset: Path = args.testset or DEFAULT_TESTSET
    all_items = load_documents(testset)
    items = filter_split(all_items, args.split)
    if args.limit:
        items = items[: args.limit]
    if not items:
        print("Tidak ada item untuk dijalankan.", flush=True)
        return 1

    judge_model = args.judge_model or os.environ.get("EVAL_LLM_MODEL") or config.llm_model
    run_id = args.run_id or (datetime.now(UTC).strftime("%Y%m%d-%H%M%S") + f"-{args.split}")
    paths = RunPaths.build(config.artifacts_dir, run_id)

    # Fail before writing any config so an unprepared method does not poison
    # the run directory with a half-filled controlled-variable record.
    for method in args.methods:
        ensure_artifacts(config, method)
    paths.run_dir.mkdir(parents=True, exist_ok=True)

    params = controlled_config(
        config=config,
        items=items,
        methods=args.methods,
        split=args.split,
        testset=testset,
        mode=args.mode,
        judge_model=judge_model,
    )
    existing = read_json(paths.config)
    if existing:
        differences = _differences(existing, params)
        if differences:
            print("Konfigurasi run berbeda dari config.json yang ada:", flush=True)
            for line in differences:
                print(f"  - {line}", flush=True)
            print("Gunakan --run-id baru atau pulihkan artefak yang berubah.", flush=True)
            return 2
    else:
        paths.config.write_text(
            json.dumps(params, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    print(
        f"Run {run_id}: {len(items)} item ({args.split}), metode "
        f"{', '.join(args.methods)}, judge {judge_model}",
        flush=True,
    )

    cache = JudgeCache(paths.cache)
    cache.load()
    scorer = None if args.no_judge else RagasScorer.create(config, judge_model)
    summaries: list[dict[str, Any]] = []
    per_method: dict[str, dict[str, Any]] = {}
    started = time.perf_counter()

    for method in args.methods:
        retriever = HybridRetriever.from_artifacts(method, config)
        pipeline = RAGPipeline(retriever, get_chat_model(config), method=method, mode=args.mode)
        responses = await run_generation(
            method=method,
            items=items,
            pipeline=pipeline,
            path=paths.responses(method),
            concurrency=args.concurrency,
            force=args.force,
            progress=_progress("gen"),
        )
        missing = [item.id for item in items if item.id not in responses]
        if not responses:
            per_method[method] = {"status": "failed", "generated": 0, "missing": len(items)}
            print(f"  [{method}] tidak ada respons yang berhasil", flush=True)
            continue

        rows: list[ScoreRow] = await run_judging(
            method=method,
            items=items,
            responses=responses,
            scorer=scorer,
            cache=cache,
            judge_model=judge_model,
            concurrency=args.concurrency,
            progress=_progress("judge"),
        )
        write_scores(paths.scores(method), rows)
        summary = summarize(method, rows)
        write_summary(paths.summary(method), summary)
        summaries.append(summary)
        judge_errors = sum(1 for row in rows if row.get("metric_errors"))
        per_method[method] = {
            "status": "completed",
            "generated": len(responses),
            "missing": len(missing),
            "scored": len(rows),
            "judge_errors": judge_errors,
            "responses": str(paths.responses(method)),
            "scores": str(paths.scores(method)),
            "summary": str(paths.summary(method)),
        }
        print(
            f"  [{method}] respons={len(responses)} skor={len(rows)} "
            f"gagal_generate={len(missing)} gagal_judge={judge_errors}",
            flush=True,
        )

    if summaries:
        write_summary_csv(paths.summary_csv, summaries)
        write_summary_md(paths.summary_md, summaries)
        paths.summary_json.write_text(
            json.dumps(wide_summary(summaries), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    status = "completed"
    missing_any = any(per_method.get(method, {}).get("missing") for method in args.methods)
    if len(summaries) != len(args.methods) or missing_any:
        status = "partial"
    manifest = _manifest(
        run_id=run_id,
        config=config,
        params=params,
        methods=args.methods,
        per_method=per_method,
        started=started,
        status=status,
    )
    paths.manifest.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Status: {status}; manifest: {paths.manifest}", flush=True)
    if summaries:
        print(paths.summary_md.read_text(encoding="utf-8"), flush=True)
    return 0 if status == "completed" else 1


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI parser."""
    parser = argparse.ArgumentParser(prog="eval.run", description="Runner eksperimen RAG.")
    parser.add_argument(
        "--methods",
        default="recursive,hierarchical,semantic",
        help="Metode chunking, pisahkan koma (default semua)",
    )
    parser.add_argument(
        "--split", choices=["dev", "test", "all"], default="dev", help="Split test set"
    )
    parser.add_argument("--testset", type=Path, help=f"Path test set (default {DEFAULT_TESTSET})")
    parser.add_argument("--run-id", help="ID run (default timestamp-split)")
    parser.add_argument("--judge-model", help="Model judge (default $EVAL_LLM_MODEL)")
    parser.add_argument(
        "--mode", choices=list(MODES), default="hybrid", help="Mode retrieval (default hybrid)"
    )
    parser.add_argument("--concurrency", type=int, default=4, help="Permintaan paralel")
    parser.add_argument("--limit", type=int, default=0, help="Batasi jumlah item (smoke test)")
    parser.add_argument("--force", action="store_true", help="Regenerasi respons yang sudah ada")
    parser.add_argument(
        "--no-judge", action="store_true", help="Lewati RAGAS; hanya metrik retrieval/refusal"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point; returns the process exit code."""
    load_env()
    args = build_parser().parse_args(argv)
    args.methods = [part.strip() for part in str(args.methods).split(",") if part.strip()]
    unknown = [method for method in args.methods if method not in registry.METHODS]
    if not args.methods or unknown:
        print(f"Metode tidak dikenal: {', '.join(unknown) or '(kosong)'}", flush=True)
        return 2
    try:
        return asyncio.run(execute(args))
    except FileNotFoundError as exc:
        print(str(exc), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
