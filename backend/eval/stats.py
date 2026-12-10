"""Statistical comparison of chunking methods (TASK-12).

Implements the analysis plan in ``docs/EVALUATION.md`` § 6:

* one Friedman test per RAGAS metric over paired per-question scores;
* Holm-corrected Wilcoxon signed-rank follow-ups when Friedman is significant;
* an unweighted six-metric composite per item, compared across methods;
* the documented tie-break (Faithfulness -> Answer Correctness -> Context Recall)
  when the top two composites are not significantly different.

Scores are read from ``scores_{method}.csv`` written by :mod:`eval.run`. Passing
several run directories averages each metric per ``(method, item)`` first, so a
multi-seed run stays paired per question while seed noise is reduced.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from scipy import stats as scipy_stats

from eval.judge import METRIC_NAMES
from eval.runner import ScoreRow, read_scores

TIE_BREAK_METRICS: tuple[str, ...] = (
    "faithfulness",
    "answer_correctness",
    "context_recall",
)
DEFAULT_BASELINE_FAITHFULNESS = 0.69
ALPHA = 0.05


def composite_value(row: ScoreRow) -> float | None:
    """Unweighted mean of the six RAGAS metrics, or ``None`` when incomplete."""
    values: list[float] = []
    for name in METRIC_NAMES:
        value = row.get(name)
        if not isinstance(value, (int, float)):
            return None
        values.append(float(value))
    return sum(values) / len(values)


def load_method_rows(
    run_dirs: Sequence[Path], methods: Sequence[str]
) -> dict[str, dict[str, ScoreRow]]:
    """Load ``scores_{method}.csv`` from one or more runs, averaging seeds.

    Returns ``method -> item_id -> row`` with numeric columns averaged across
    runs and ``type``/``split`` taken from the first run that has the item.
    """
    if not run_dirs:
        raise ValueError("minimal satu run directory")

    collected: dict[str, dict[str, dict[str, list[float]]]] = {method: {} for method in methods}
    identity: dict[str, dict[str, ScoreRow]] = {method: {} for method in methods}
    counts: dict[str, dict[str, int]] = {method: {} for method in methods}

    for run_dir in run_dirs:
        for method in methods:
            path = run_dir / f"scores_{method}.csv"
            for row in read_scores(path):
                item_id = str(row.get("id"))
                identity[method].setdefault(item_id, row)
                counts[method][item_id] = counts[method].get(item_id, 0) + 1
                bucket = collected[method].setdefault(item_id, {})
                for name in METRIC_NAMES:
                    value = row.get(name)
                    if isinstance(value, (int, float)):
                        bucket.setdefault(name, []).append(float(value))

    averaged: dict[str, dict[str, ScoreRow]] = {}
    for method in methods:
        averaged[method] = {}
        for item_id, base in identity[method].items():
            merged: ScoreRow = dict(base)
            for name, values in collected[method][item_id].items():
                merged[name] = sum(values) / len(values)
            averaged[method][item_id] = merged
    return averaged


def _paired(
    rows_by_method: dict[str, dict[str, ScoreRow]],
    methods: Sequence[str],
    value_fn: Callable[[ScoreRow], float | None],
) -> list[str]:
    """Item ids that every method scored with a non-null value."""
    if not methods:
        return []
    common = set(rows_by_method[methods[0]])
    for method in methods[1:]:
        common &= set(rows_by_method[method])
    selected: list[str] = []
    for item_id in sorted(common):
        if all(value_fn(rows_by_method[method][item_id]) is not None for method in methods):
            selected.append(item_id)
    return selected


def _as_float(row: ScoreRow, name: str) -> float | None:
    value = row.get(name)
    return float(value) if isinstance(value, (int, float)) else None


def _metric_getter(name: str) -> Callable[[ScoreRow], float | None]:
    def get(row: ScoreRow) -> float | None:
        return _as_float(row, name)

    return get


def friedman_test(columns: Sequence[Sequence[float]]) -> dict[str, Any]:
    """Friedman test over ``k`` paired columns; graceful for degenerate input."""
    usable = [list(column) for column in columns if column]
    n = min((len(column) for column in usable), default=0)
    result: dict[str, Any] = {"statistic": None, "p_value": None, "n": n, "k": len(usable)}
    if len(usable) < 3 or n < 2:
        return result
    try:
        outcome = scipy_stats.friedmanchisquare(*(column[:n] for column in usable))
    except ValueError:
        return result
    result["statistic"] = float(outcome.statistic)
    p_value = float(outcome.pvalue)
    result["p_value"] = p_value if p_value == p_value else None  # drop NaN
    return result


def holm_adjust(p_values: Sequence[float | None]) -> list[float | None]:
    """Holm-Bonferroni adjustment, preserving input order."""
    indexed = [(index, p) for index, p in enumerate(p_values) if p is not None]
    if not indexed:
        return [None] * len(p_values)
    indexed.sort(key=lambda pair: pair[1] or 1.0)
    total = len(indexed)
    adjusted: dict[int, float] = {}
    running = 0.0
    for rank, (index, p) in enumerate(indexed):
        assert p is not None
        candidate = min(1.0, (total - rank) * p)
        running = max(running, candidate)
        adjusted[index] = running
    return [adjusted.get(index) for index in range(len(p_values))]


def wilcoxon_pairs(
    item_ids: Sequence[str],
    values: dict[str, list[float]],
    method_a: str,
    method_b: str,
) -> dict[str, Any]:
    """Two-sided Wilcoxon signed-rank test for one method pair."""
    left = values.get(method_a, [])
    right = values.get(method_b, [])
    n = min(len(left), len(right))
    result: dict[str, Any] = {
        "n": n,
        "statistic": None,
        "p_value": None,
        "median_diff": None,
    }
    if n < 1:
        return result
    diffs = [a - b for a, b in zip(left[:n], right[:n], strict=True)]
    nonzero = [diff for diff in diffs if diff != 0]
    result["median_diff"] = float(sorted(diffs)[len(diffs) // 2])
    if not nonzero:
        # Identical samples: no evidence of a difference.
        result["p_value"] = 1.0
        return result
    try:
        outcome = scipy_stats.wilcoxon(left[:n], right[:n], zero_method="wilcox")
    except ValueError:
        return result
    result["statistic"] = float(outcome.statistic)
    result["p_value"] = float(outcome.pvalue)
    return result


def _compare_metric(
    rows_by_method: dict[str, dict[str, ScoreRow]],
    methods: Sequence[str],
    metric: str,
    value_fn: Callable[[ScoreRow], float | None],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Friedman result plus Holm-corrected pairwise rows for one metric."""
    item_ids = _paired(rows_by_method, methods, value_fn)
    values = {
        method: [float(value_fn(rows_by_method[method][item_id]) or 0.0) for item_id in item_ids]
        for method in methods
    }
    friedman = friedman_test([values[method] for method in methods])

    pairs: list[tuple[str, str]] = []
    for index, left in enumerate(methods):
        for right in methods[index + 1 :]:
            pairs.append((left, right))
    raw = [wilcoxon_pairs(item_ids, values, left, right) for left, right in pairs]
    adjusted = holm_adjust([pair["p_value"] for pair in raw])
    pairwise: list[dict[str, Any]] = []
    for (left, right), outcome, p_adjusted in zip(pairs, raw, adjusted, strict=True):
        pairwise.append(
            {
                "metric": metric,
                "left": left,
                "right": right,
                "n": max(0, int(outcome["n"])),
                "statistic": outcome["statistic"],
                "p_value": outcome["p_value"],
                "p_adjusted": p_adjusted,
                "median_diff": outcome["median_diff"],
                "significant": bool(p_adjusted is not None and p_adjusted < ALPHA),
            }
        )
    return friedman, pairwise


def _mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _std(values: Sequence[float]) -> float | None:
    if len(values) < 2:
        return 0.0 if values else None
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
    return math.sqrt(variance)


def summarise_methods(
    rows_by_method: dict[str, dict[str, ScoreRow]],
    methods: Sequence[str],
) -> dict[str, dict[str, Any]]:
    """Per-method metric means over answerable items carrying a composite."""
    summaries: dict[str, dict[str, Any]] = {}
    for method in methods:
        rows = list(rows_by_method[method].values())
        answerable = [row for row in rows if row.get("type") != "unanswerable"]
        scored = [row for row in answerable if composite_value(row) is not None]
        composites = [value for row in scored if (value := composite_value(row)) is not None]
        metrics: dict[str, float | None] = {}
        metric_std: dict[str, float | None] = {}
        for name in METRIC_NAMES:
            values = [value for row in scored if (value := _as_float(row, name)) is not None]
            metrics[name] = _mean(values)
            metric_std[name] = _std(values)
        summaries[method] = {
            "n_items": len(rows),
            "n_answerable": len(answerable),
            "n_scored": len(scored),
            "metrics": metrics,
            "metric_std": metric_std,
            "composite": _mean(composites),
            "composite_std": _std(composites),
        }
    return summaries


def decide_best(
    summaries: dict[str, dict[str, Any]],
    composite_pairs: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Pick the best method, applying the documented tie-break."""
    ranked = sorted(
        summaries,
        key=lambda method: (
            summaries[method]["composite"]
            if summaries[method]["composite"] is not None
            else float("-inf")
        ),
        reverse=True,
    )
    if not ranked:
        return {"method": None, "reason": "tidak ada metode dengan skor"}
    top = ranked[0]
    if summaries[top]["composite"] is None:
        return {"method": None, "reason": "tidak ada skor gabungan"}
    if not composite_pairs:
        # No comparable pair (single method or untestable data): rank only.
        return {"method": top, "reason": "skor gabungan tertinggi", "tied": [top]}

    if len(ranked) == 1:
        return {"method": top, "reason": "satu-satunya metode", "tied": [top]}

    runner_up = ranked[1]
    outcome = next(
        (pair for pair in composite_pairs if {pair["left"], pair["right"]} == {top, runner_up}),
        None,
    )
    if outcome is None:
        return {"method": top, "reason": "skor gabungan tertinggi", "tied": [top]}

    diff = outcome["median_diff"] or 0.0
    # median_diff is median(left - right); map it to top vs runner-up.
    top_minus_runner = diff if outcome["left"] == top else -diff
    if outcome["significant"] and top_minus_runner < 0:
        # The leader loses the direct comparison: rank 2 wins.
        return {
            "method": runner_up,
            "reason": "berbeda signifikan dari peringkat 1",
            "tied": [runner_up],
        }
    if outcome["significant"]:
        return {
            "method": top,
            "reason": "skor gabungan tertinggi dan berbeda signifikan",
            "tied": [top],
        }

    # Not significant against rank 2: the documented tie-break decides between
    # exactly these two, so a lower-ranked method cannot win on one metric.
    def key(method: str) -> tuple[float, ...]:
        return (
            *(summaries[method]["metrics"].get(name) or 0.0 for name in TIE_BREAK_METRICS),
            summaries[method]["composite"] or 0.0,
        )

    tied = [top, runner_up]
    chosen = max(tied, key=key)
    return {
        "method": chosen,
        "reason": "seri statistik dengan peringkat 2; tie-break "
        "Faithfulness -> Answer Correctness -> Context Recall",
        "tied": sorted(tied, key=key, reverse=True),
    }


def analyse(
    rows_by_method: dict[str, dict[str, ScoreRow]],
    methods: Sequence[str],
    *,
    baseline_faithfulness: float = DEFAULT_BASELINE_FAITHFULNESS,
) -> dict[str, Any]:
    """Run the full § 6 analysis and return a JSON-ready mapping."""
    summaries = summarise_methods(rows_by_method, methods)

    friedman: dict[str, Any] = {}
    pairwise: list[dict[str, Any]] = []
    for name in METRIC_NAMES:
        test, pairs = _compare_metric(rows_by_method, methods, name, _metric_getter(name))
        friedman[name] = test
        pairwise.extend(pairs)

    composite_test, composite_pairs = _compare_metric(
        rows_by_method, methods, "composite", composite_value
    )
    friedman["composite"] = composite_test
    pairwise.extend(composite_pairs)

    best = decide_best(summaries, composite_pairs)
    best_faithfulness = (
        summaries[best["method"]]["metrics"].get("faithfulness") if best.get("method") else None
    )
    return {
        "methods": list(methods),
        "alpha": ALPHA,
        "tie_break": list(TIE_BREAK_METRICS),
        "summaries": summaries,
        "friedman": friedman,
        "pairwise": pairwise,
        "best": best,
        "baseline": {
            "faithfulness": baseline_faithfulness,
            "best_faithfulness": best_faithfulness,
            "delta": (
                None if best_faithfulness is None else best_faithfulness - baseline_faithfulness
            ),
        },
    }


def _fmt(value: float | None, digits: int = 3) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def _fmt_p(value: float | None) -> str:
    if value is None:
        return "—"
    return "<0,001" if value < 0.001 else f"{value:.3f}"


def markdown(analysis: dict[str, Any], *, include_scores: bool = True) -> str:
    """Render the statistical analysis as a markdown section.

    ``include_scores=False`` drops the metric table, for reports that already
    print it (``eval.report`` assembles its own main table).
    """
    methods: list[str] = list(analysis["methods"])
    summaries: dict[str, dict[str, Any]] = analysis["summaries"]
    lines = ["## Perbandingan Metode", ""]
    if include_scores:
        lines.extend(
            [
                "| Metode | " + " | ".join(METRIC_NAMES) + " | Gabungan | n |",
                "|---|" + "---:|" * (len(METRIC_NAMES) + 2),
            ]
        )
        for method in methods:
            summary = summaries[method]
            cells = [
                f"{_fmt(summary['metrics'][name])} ± {_fmt(summary['metric_std'][name])}"
                for name in METRIC_NAMES
            ]
            lines.append(
                f"| `{method}` | "
                + " | ".join(cells)
                + f" | **{_fmt(summary['composite'])}** | {summary['n_scored']} |"
            )
        lines.append("")

    lines.extend(
        [
            "",
            "### Uji Friedman per Metrik",
            "",
            "| Metrik | χ² | p | n | Status |",
            "|---|---:|---:|---:|---|",
        ]
    )
    for name in (*METRIC_NAMES, "composite"):
        result = analysis["friedman"][name]
        p_value = result.get("p_value")
        if p_value is None:
            status = "tidak dapat diuji"
        elif p_value < analysis["alpha"]:
            status = "signifikan"
        else:
            status = "tidak signifikan"
        lines.append(
            f"| `{name}` | {_fmt(result.get('statistic'))} | {_fmt_p(p_value)} "
            f"| {result.get('n')} | {status} |"
        )

    composite_pairs = [pair for pair in analysis["pairwise"] if pair["metric"] == "composite"]
    lines.extend(
        [
            "",
            "### Wilcoxon Berpasangan — Skor Gabungan (Holm)",
            "",
            "| A | B | n | median(A-B) | p | p Holm | Keputusan |",
            "|---|---|---:|---:|---:|---:|---|",
        ]
    )
    for pair in composite_pairs:
        decision = "berbeda" if pair["significant"] else "tidak berbeda"
        lines.append(
            f"| `{pair['left']}` | `{pair['right']}` | {pair['n']} "
            f"| {_fmt(pair['median_diff'])} | {_fmt_p(pair['p_value'])} "
            f"| {_fmt_p(pair['p_adjusted'])} | {decision} |"
        )

    best = analysis["best"]
    baseline = analysis["baseline"]
    lines.extend(
        [
            "",
            "### Keputusan",
            "",
            f"- Metode terbaik: **`{best.get('method')}`** ({best.get('reason')}).",
            f"- Faithfulness metode terbaik: **{_fmt(baseline['best_faithfulness'])}** "
            f"vs baseline {_fmt(baseline['faithfulness'])} "
            f"(Δ {_fmt(baseline['delta'])}, catatan: korpus & dataset berbeda).",
            "",
        ]
    )
    return "\n".join(lines)


def write_stats(path: Path, analysis: dict[str, Any]) -> None:
    """Write ``stats.json`` plus ``stats.md`` next to it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(analysis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    path.with_suffix(".md").write_text(markdown(analysis), encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    """CLI parser shared with :mod:`eval.report`."""
    parser = argparse.ArgumentParser(
        prog="eval.stats", description="Analisis statistik eksperimen."
    )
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
    parser.add_argument("--out", type=Path, help="Direktori keluaran (default run pertama)")
    parser.add_argument(
        "--baseline-faithfulness",
        type=float,
        default=DEFAULT_BASELINE_FAITHFULNESS,
        help="Baseline pembanding (Rahman et al., 2025)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point; returns the process exit code."""
    args = build_parser().parse_args(argv)
    methods = [part.strip() for part in args.methods.split(",") if part.strip()]
    run_dirs: list[Path] = list(args.run_dir)
    rows = load_method_rows(run_dirs, methods)
    analysis = analyse(rows, methods, baseline_faithfulness=args.baseline_faithfulness)
    out = args.out or run_dirs[0]
    write_stats(out / "stats.json", analysis)
    print(markdown(analysis), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
