"""Report generation for the chunking experiment (TASK-12).

Consumes ``scores_{method}.csv`` and ``responses_{method}.jsonl`` from one or
more run directories and writes the deliverables required by
``docs/EVALUATION.md`` § 6:

* ``tables/summary.md`` and ``tables/summary.csv`` — 6 metrics x 3 methods,
* ``tables/per_type.md`` — the same split by question type,
* ``figures/bar.png``, ``figures/radar.png``, ``figures/boxplot.png``,
* ``failures.md`` — qualitative failure examples per method,
* ``summary.md`` — the assembled report, including the statistics section.

Charts use the non-interactive Agg backend so the command works headless.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from eval import stats as stats_module
from eval.judge import METRIC_NAMES
from eval.runner import ScoreRow, read_jsonl

FAILURE_EXAMPLES_PER_METHOD = 10
LOW_SCORE = 0.5
SHORT_LABELS: dict[str, str] = {
    "context_precision": "CtxPrec",
    "context_recall": "CtxRec",
    "faithfulness": "Faith",
    "answer_relevancy": "AnsRel",
    "answer_correctness": "AnsCorr",
    "semantic_similarity": "SemSim",
}
METHOD_COLORS: dict[str, str] = {
    "recursive": "#2563eb",
    "hierarchical": "#ea580c",
    "semantic": "#059669",
}


def _color(method: str, index: int) -> str:
    return METHOD_COLORS.get(method, f"C{index}")


def _fmt(value: float | None, digits: int = 3) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def _write_csv(path: Path, header: Sequence[str], rows: Sequence[Sequence[Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def summary_table(analysis: dict[str, Any]) -> tuple[list[str], list[list[Any]]]:
    """Header and rows for the main 3x6 table."""
    header = ["method", *METRIC_NAMES, *[f"{name}_std" for name in METRIC_NAMES], "composite", "n"]
    rows: list[list[Any]] = []
    for method in analysis["methods"]:
        summary = analysis["summaries"][method]
        rows.append(
            [
                method,
                *[summary["metrics"][name] for name in METRIC_NAMES],
                *[summary["metric_std"][name] for name in METRIC_NAMES],
                summary["composite"],
                summary["n_scored"],
            ]
        )
    return header, rows


def per_type_rows(
    rows_by_method: dict[str, dict[str, ScoreRow]],
    methods: Sequence[str],
) -> tuple[list[str], list[list[Any]]]:
    """Header and rows for the per-question-type table."""
    types: list[str] = []
    for method in methods:
        for row in rows_by_method[method].values():
            kind = str(row.get("type"))
            if kind not in types:
                types.append(kind)
    types.sort()

    header = ["method", "type", "n", *METRIC_NAMES, "composite"]
    rows: list[list[Any]] = []
    for method in methods:
        for kind in types:
            subset = [
                row
                for row in rows_by_method[method].values()
                if str(row.get("type")) == kind and stats_module.composite_value(row) is not None
            ]
            if not subset:
                continue
            cells: list[Any] = [method, kind, len(subset)]
            for name in METRIC_NAMES:
                values = [
                    float(value)
                    for row in subset
                    if isinstance((value := row.get(name)), (int, float))
                ]
                cells.append(sum(values) / len(values) if values else None)
            composites = [
                value for row in subset if (value := stats_module.composite_value(row)) is not None
            ]
            cells.append(sum(composites) / len(composites) if composites else None)
            rows.append(cells)
    return header, rows


def _save(figure: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.tight_layout()
    figure.savefig(path, dpi=160)
    plt.close(figure)


def bar_figure(analysis: dict[str, Any], path: Path) -> None:
    """Grouped bar chart: one group per metric, one bar per method."""
    methods: list[str] = list(analysis["methods"])
    width = 0.8 / max(1, len(methods))
    figure, axis = plt.subplots(figsize=(9, 4.6))
    positions = range(len(METRIC_NAMES))
    for index, method in enumerate(methods):
        summary = analysis["summaries"][method]
        offsets = [position - 0.4 + width / 2 + index * width for position in positions]
        values = [summary["metrics"][name] or 0.0 for name in METRIC_NAMES]
        errors = [summary["metric_std"][name] or 0.0 for name in METRIC_NAMES]
        axis.bar(
            offsets,
            values,
            width=width,
            yerr=errors,
            capsize=2,
            label=method,
            color=_color(method, index),
            alpha=0.88,
        )
    axis.set_xticks(list(positions))
    axis.set_xticklabels([SHORT_LABELS[name] for name in METRIC_NAMES])
    axis.set_ylabel("Skor rata-rata")
    axis.set_ylim(0, 1.05)
    axis.grid(axis="y", alpha=0.25)
    axis.legend(frameon=False, ncol=len(methods))
    axis.set_title("Perbandingan metrik RAGAS per metode chunking")
    _save(figure, path)


def radar_figure(analysis: dict[str, Any], path: Path) -> None:
    """Radar chart of the six metrics."""
    import math

    angles = [index / len(METRIC_NAMES) * 2 * math.pi for index in range(len(METRIC_NAMES))]
    figure, axis = plt.subplots(figsize=(5.6, 5.6), subplot_kw={"polar": True})
    for index, method in enumerate(analysis["methods"]):
        summary = analysis["summaries"][method]
        values = [summary["metrics"][name] or 0.0 for name in METRIC_NAMES]
        axis.plot(
            [*angles, angles[0]],
            [*values, values[0]],
            linewidth=1.8,
            label=method,
            color=_color(method, index),
        )
        axis.fill(
            [*angles, angles[0]], [*values, values[0]], alpha=0.08, color=_color(method, index)
        )
    axis.set_xticks(angles)
    axis.set_xticklabels([SHORT_LABELS[name] for name in METRIC_NAMES])
    axis.set_ylim(0, 1)
    axis.set_title("Profil metrik per metode", pad=18)
    axis.legend(loc="upper right", bbox_to_anchor=(1.24, 1.1), frameon=False)
    _save(figure, path)


def boxplot_figure(
    rows_by_method: dict[str, dict[str, ScoreRow]],
    methods: Sequence[str],
    path: Path,
) -> None:
    """Boxplot of per-question composite scores."""
    data: list[list[float]] = []
    labels: list[str] = []
    for method in methods:
        values = [
            value
            for row in rows_by_method[method].values()
            if row.get("type") != "unanswerable"
            and (value := stats_module.composite_value(row)) is not None
        ]
        data.append(values)
        labels.append(method)
    figure, axis = plt.subplots(figsize=(6.4, 4.4))
    boxplot = axis.boxplot(data, tick_labels=labels, patch_artist=True, widths=0.55)
    for index, patch in enumerate(boxplot["boxes"]):
        patch.set_facecolor(_color(methods[index], index))
        patch.set_alpha(0.35)
    axis.set_ylabel("Skor gabungan per pertanyaan")
    axis.set_ylim(0, 1.02)
    axis.grid(axis="y", alpha=0.25)
    axis.set_title("Sebaran skor gabungan (6 metrik)")
    _save(figure, path)


def _answer_excerpt(text: str, limit: int = 240) -> str:
    collapsed = " ".join(str(text).split())
    return collapsed if len(collapsed) <= limit else collapsed[: limit - 1] + "…"


def failure_examples(
    rows_by_method: dict[str, dict[str, ScoreRow]],
    responses: dict[str, dict[str, dict[str, Any]]],
    methods: Sequence[str],
    *,
    per_method: int = FAILURE_EXAMPLES_PER_METHOD,
) -> dict[str, list[dict[str, Any]]]:
    """Lowest-scoring answerable items per method, with answer excerpts."""
    failures: dict[str, list[dict[str, Any]]] = {}
    for method in methods:
        candidates: list[tuple[float, ScoreRow]] = []
        for row in rows_by_method[method].values():
            if row.get("type") == "unanswerable":
                continue
            composite = stats_module.composite_value(row)
            if composite is None:
                continue
            candidates.append((composite, row))
        candidates.sort(key=lambda pair: pair[0])
        examples: list[dict[str, Any]] = []
        for composite, row in candidates[:per_method]:
            item_id = str(row.get("id"))
            response = responses.get(method, {}).get(item_id, {})
            examples.append(
                {
                    "id": item_id,
                    "type": row.get("type"),
                    "composite": composite,
                    "faithfulness": row.get("faithfulness"),
                    "answer_correctness": row.get("answer_correctness"),
                    "context_recall": row.get("context_recall"),
                    "hit_at_5": row.get("hit_at_5"),
                    "question": _answer_excerpt(response.get("question", ""), 200),
                    "answer": _answer_excerpt(response.get("answer", "")),
                    "reference": _answer_excerpt(response.get("reference", ""), 200),
                }
            )
        failures[method] = examples
    return failures


def failure_markdown(failures: dict[str, list[dict[str, Any]]]) -> str:
    """Render failure examples grouped by method."""
    lines = [
        "## Contoh Kegagalan",
        "",
        f"Sepuluh item skor-gabungan terendah per metode (di luar item `unanswerable`). "
        f"Ambang perhatian: faithfulness < {LOW_SCORE}.",
        "",
    ]
    for method, examples in failures.items():
        lines.append(f"### `{method}`")
        lines.append("")
        if not examples:
            lines.extend(["Tidak ada item yang dapat dinilai.", ""])
            continue
        lines.append("| ID | Tipe | Gabungan | Faith | AnsCorr | CtxRec | Hit@5 | Pertanyaan |")
        lines.append("|---|---|---:|---:|---:|---:|---:|---|")
        for example in examples:
            question = str(example["question"]).replace("|", "\\|")
            lines.append(
                f"| `{example['id']}` | {example['type']} | {_fmt(example['composite'])} "
                f"| {_fmt(example['faithfulness'])} | {_fmt(example['answer_correctness'])} "
                f"| {_fmt(example['context_recall'])} | {_fmt(example['hit_at_5'], 0)} "
                f"| {question} |"
            )
        lines.append("")
        for example in examples[:3]:
            lines.append(f"**`{example['id']}`** — {example['question']}")
            lines.append("")
            lines.append(f"- Jawaban: {example['answer']}")
            lines.append(f"- Referensi: {example['reference']}")
            lines.append("")
    return "\n".join(lines)


def load_responses(run_dirs: Sequence[Path], method: str) -> dict[str, dict[str, Any]]:
    """Latest response record per item id across runs (later wins)."""
    merged: dict[str, dict[str, Any]] = {}
    for run_dir in run_dirs:
        for record in read_jsonl(run_dir / f"responses_{method}.jsonl"):
            item_id = record.get("id")
            if isinstance(item_id, str):
                merged[item_id] = record
    return merged


def build(
    run_dirs: Sequence[Path],
    *,
    out_dir: Path,
    methods: Sequence[str],
    baseline_faithfulness: float = stats_module.DEFAULT_BASELINE_FAITHFULNESS,
) -> dict[str, Any]:
    """Generate every report artefact and return the analysis mapping."""
    rows_by_method = stats_module.load_method_rows(run_dirs, methods)
    analysis = stats_module.analyse(
        rows_by_method, methods, baseline_faithfulness=baseline_faithfulness
    )

    tables = out_dir / "tables"
    figures = out_dir / "figures"
    tables.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)

    header, rows = summary_table(analysis)
    _write_csv(tables / "summary.csv", header, rows)
    lines = [
        "| Metode | " + " | ".join(METRIC_NAMES) + " | Gabungan | n |",
        "|---|" + "---:|" * (len(METRIC_NAMES) + 2),
    ]
    for row in rows:
        method = row[0]
        cells = [
            f"{_fmt(value)} ± {_fmt(std)}" for value, std in zip(row[1:7], row[7:13], strict=True)
        ]
        lines.append(
            f"| `{method}` | " + " | ".join(cells) + f" | **{_fmt(row[13])}** | {row[14]} |"
        )
    (tables / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    type_header, type_rows = per_type_rows(rows_by_method, methods)
    _write_csv(tables / "per_type.csv", type_header, type_rows)
    type_lines = [
        "| Metode | Tipe | n | " + " | ".join(METRIC_NAMES) + " | Gabungan |",
        "|---|---|---:|" + "---:|" * (len(METRIC_NAMES) + 1),
    ]
    for type_row in type_rows:
        type_cells = " | ".join(_fmt(value) for value in type_row[3:])
        type_lines.append(f"| `{type_row[0]}` | `{type_row[1]}` | {type_row[2]} | {type_cells} |")
    (tables / "per_type.md").write_text("\n".join(type_lines) + "\n", encoding="utf-8")

    bar_figure(analysis, figures / "bar.png")
    radar_figure(analysis, figures / "radar.png")
    boxplot_figure(rows_by_method, methods, figures / "boxplot.png")

    responses = {method: load_responses(run_dirs, method) for method in methods}
    failures = failure_examples(rows_by_method, responses, methods)
    (out_dir / "failures.md").write_text(failure_markdown(failures), encoding="utf-8")

    stats_module.write_stats(out_dir / "stats.json", analysis)

    report = "\n".join(
        [
            "# Laporan Eksperimen Perbandingan Metode Chunking",
            "",
            f"- Run: {', '.join(str(path) for path in run_dirs)}",
            f"- Metode: {', '.join(methods)}",
            "- Item dinilai per metode: "
            + ", ".join(
                f"`{method}` {analysis['summaries'][method]['n_scored']}" for method in methods
            ),
            "",
            "## Tabel Utama",
            "",
            *lines,
            "",
            "## Rincian per Tipe",
            "",
            *type_lines,
            "",
            stats_module.markdown(analysis, include_scores=False),
            "",
            "## Gambar",
            "",
            "![Bar](figures/bar.png)",
            "",
            "![Radar](figures/radar.png)",
            "",
            "![Boxplot](figures/boxplot.png)",
            "",
            (out_dir / "failures.md").read_text(encoding="utf-8"),
        ]
    )
    (out_dir / "summary.md").write_text(report, encoding="utf-8")
    (out_dir / "summary.json").write_text(
        json.dumps(analysis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return analysis


def build_parser() -> argparse.ArgumentParser:
    """CLI parser for the report generator."""
    parser = argparse.ArgumentParser(prog="eval.report", description="Laporan eksperimen RAG.")
    parser.add_argument(
        "--run-dir",
        type=Path,
        action="append",
        required=True,
        help="Direktori run (boleh berulang untuk beberapa seed)",
    )
    parser.add_argument(
        "--methods",
        default="recursive,hierarchical,semantic",
        help="Metode chunking, pisahkan koma",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("../docs/results"),
        help="Direktori keluaran (default docs/results)",
    )
    parser.add_argument(
        "--baseline-faithfulness",
        type=float,
        default=stats_module.DEFAULT_BASELINE_FAITHFULNESS,
        help="Baseline pembanding (Rahman et al., 2025)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point; returns the process exit code."""
    args = build_parser().parse_args(argv)
    methods = [part.strip() for part in args.methods.split(",") if part.strip()]
    analysis = build(
        list(args.run_dir),
        out_dir=args.out,
        methods=methods,
        baseline_faithfulness=args.baseline_faithfulness,
    )
    print(f"Laporan ditulis ke {args.out}")
    print(f"Metode terbaik: {analysis['best'].get('method')} ({analysis['best'].get('reason')})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
