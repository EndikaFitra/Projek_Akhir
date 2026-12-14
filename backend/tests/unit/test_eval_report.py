"""Tests for TASK-12 analysis and reporting (no LLM, no network)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from eval import report
from eval import stats as stats_module
from eval.judge import METRIC_NAMES
from eval.runner import SCORE_COLUMNS, read_scores, write_scores


def make_row(
    item_id: str,
    *,
    method: str = "recursive",
    kind: str = "factual",
    score: float = 0.6,
    offset: float = 0.0,
) -> dict:
    values = {
        name: min(1.0, score + offset + index * 0.01) for index, name in enumerate(METRIC_NAMES)
    }
    return {
        "id": item_id,
        "type": kind,
        "split": "test",
        **values,
        "hit_at_5": 1.0,
        "mrr": 1.0,
        "refusal_correct": None,
        "latency_retrieval_ms": 40,
        "latency_generation_ms": 400,
        "latency_total_ms": 440,
        "prompt_tokens": 100,
        "completion_tokens": 50,
        "metric_errors": {},
    }


def write_run(tmp_path: Path, name: str, rows_by_method: dict[str, list[dict]]) -> Path:
    run_dir = tmp_path / name
    run_dir.mkdir(parents=True)
    for method, rows in rows_by_method.items():
        write_scores(run_dir / f"scores_{method}.csv", rows)
        lines = [
            json.dumps(
                {
                    "id": row["id"],
                    "question": f"Pertanyaan {row['id']}",
                    "answer": f"Jawaban {row['id']}",
                    "reference": f"Referensi {row['id']}",
                },
                ensure_ascii=False,
            )
            for row in rows
        ]
        (run_dir / f"responses_{method}.jsonl").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )
    return run_dir


def test_read_scores_round_trips_numeric_columns(tmp_path: Path) -> None:
    rows = [make_row("Q1"), make_row("Q2", kind="unanswerable", score=0.1)]
    rows[1]["metric_errors"] = {"faithfulness": "boom"}
    path = tmp_path / "scores.csv"
    write_scores(path, rows)

    restored = read_scores(path)

    assert [row["id"] for row in restored] == ["Q1", "Q2"]
    assert restored[0]["faithfulness"] == pytest.approx(rows[0]["faithfulness"])
    assert restored[1]["metric_errors"] == {"faithfulness": "boom"}
    assert set(restored[0]) == set(SCORE_COLUMNS)
    assert restored[1]["refusal_correct"] is None


def test_read_scores_missing_file_is_empty(tmp_path: Path) -> None:
    assert read_scores(tmp_path / "nope.csv") == []


def test_composite_value_requires_every_metric() -> None:
    row = make_row("Q1")
    assert stats_module.composite_value(row) == pytest.approx(
        sum(row[name] for name in METRIC_NAMES) / len(METRIC_NAMES)
    )
    row["answer_correctness"] = None
    assert stats_module.composite_value(row) is None


def test_load_method_rows_averages_seeds(tmp_path: Path) -> None:
    first = write_run(tmp_path, "seed1", {"recursive": [make_row("Q1", score=0.5)]})
    second = write_run(tmp_path, "seed2", {"recursive": [make_row("Q1", score=0.7)]})

    rows = stats_module.load_method_rows([first, second], ["recursive"])

    expected = (
        make_row("Q1", score=0.5)["faithfulness"] + make_row("Q1", score=0.7)["faithfulness"]
    ) / 2
    assert rows["recursive"]["Q1"]["faithfulness"] == pytest.approx(expected)


def test_holm_adjust_is_monotone_and_capped() -> None:
    adjusted = stats_module.holm_adjust([0.01, 0.04, None, 0.03])
    assert adjusted[2] is None
    assert adjusted[0] == pytest.approx(0.03)
    assert adjusted[1] == pytest.approx(0.06)
    assert adjusted[3] == pytest.approx(0.06)
    assert stats_module.holm_adjust([0.5, 0.9]) == [pytest.approx(1.0), pytest.approx(1.0)]


def test_friedman_needs_three_methods() -> None:
    assert stats_module.friedman_test([[0.1, 0.2], [0.2, 0.3]])["p_value"] is None
    result = stats_module.friedman_test([[0.1, 0.2, 0.3], [0.4, 0.5, 0.6], [0.7, 0.8, 0.9]])
    assert result["n"] == 3
    assert result["k"] == 3
    assert result["p_value"] is not None and result["p_value"] <= 1.0


def test_wilcoxon_identical_samples_is_not_significant() -> None:
    values = {"a": [0.5, 0.6, 0.7], "b": [0.5, 0.6, 0.7]}
    outcome = stats_module.wilcoxon_pairs(["Q1", "Q2", "Q3"], values, "a", "b")
    assert outcome["p_value"] == 1.0
    assert outcome["median_diff"] == 0.0


def test_analyse_detects_dominant_method(tmp_path: Path) -> None:
    methods = ["recursive", "hierarchical", "semantic"]
    rows = {
        "recursive": [make_row(f"Q{i}", score=0.3) for i in range(1, 9)],
        "hierarchical": [make_row(f"Q{i}", score=0.8) for i in range(1, 9)],
        "semantic": [make_row(f"Q{i}", score=0.5) for i in range(1, 9)],
    }
    run_dir = write_run(tmp_path, "run", rows)

    loaded = stats_module.load_method_rows([run_dir], methods)
    analysis = stats_module.analyse(loaded, methods)

    assert analysis["best"]["method"] == "hierarchical"
    assert (
        analysis["summaries"]["hierarchical"]["composite"]
        > analysis["summaries"]["semantic"]["composite"]
    )
    assert set(analysis["friedman"]) == {*METRIC_NAMES, "composite"}
    assert math.isclose(
        analysis["baseline"]["delta"],
        analysis["baseline"]["best_faithfulness"] - stats_module.DEFAULT_BASELINE_FAITHFULNESS,
    )


def test_decide_best_uses_tie_break_when_not_significant() -> None:
    summaries = {
        "a": {
            "metrics": {"faithfulness": 0.9, "answer_correctness": 0.9, "context_recall": 0.9},
            "composite": 0.8,
        },
        "b": {
            "metrics": {"faithfulness": 0.7, "answer_correctness": 0.7, "context_recall": 0.7},
            "composite": 0.79,
        },
    }
    outcome = stats_module.decide_best(summaries, [])
    assert outcome["method"] == "a"  # highest composite wins when no test says otherwise

    # b (the leader) is significantly worse than a: the leader is discarded.
    outcome = stats_module.decide_best(
        summaries, [{"left": "a", "right": "b", "significant": True, "median_diff": 0.05}]
    )
    assert outcome["method"] == "a"
    assert outcome["tied"] == ["a"]

    # b is significantly better than a: the leader stands.
    outcome = stats_module.decide_best(
        summaries, [{"left": "a", "right": "b", "significant": True, "median_diff": -0.05}]
    )
    assert outcome["method"] == "b"
    assert outcome["tied"] == ["b"]

    # Not significant: only rank 1 and rank 2 stay tied and the documented
    # tie-break decides.
    outcome = stats_module.decide_best(
        summaries, [{"left": "a", "right": "b", "significant": False, "median_diff": 0.05}]
    )
    assert outcome["method"] == "a"
    assert outcome["tied"] == ["a", "b"]


def test_tie_break_never_promotes_a_lower_ranked_method() -> None:
    """§ 6 compares the leader with rank 2 only, not with every method."""
    summaries = {
        "recursive": {
            "metrics": {"faithfulness": 0.70, "answer_correctness": 0.60, "context_recall": 0.80},
            "composite": 0.772,
        },
        "hierarchical": {
            "metrics": {"faithfulness": 0.96, "answer_correctness": 0.58, "context_recall": 0.78},
            "composite": 0.759,
        },
        "semantic": {
            "metrics": {"faithfulness": 0.99, "answer_correctness": 0.99, "context_recall": 0.99},
            "composite": 0.400,
        },
    }
    pairs = [
        {"left": "recursive", "right": "hierarchical", "significant": False, "median_diff": 0.01},
        {"left": "recursive", "right": "semantic", "significant": False, "median_diff": 0.3},
        {"left": "hierarchical", "right": "semantic", "significant": False, "median_diff": 0.3},
    ]

    outcome = stats_module.decide_best(summaries, pairs)

    assert outcome["method"] == "hierarchical"  # better faithfulness than rank 1
    assert outcome["tied"] == ["hierarchical", "recursive"]
    assert "semantic" not in outcome["tied"]


def test_markdown_contains_tables_and_decision() -> None:
    methods = ["recursive", "hierarchical", "semantic"]
    rows = {
        method: {f"Q{i}": make_row(f"Q{i}", score=score) for i in range(1, 6)}
        for method, score in zip(methods, (0.3, 0.7, 0.5), strict=True)
    }
    analysis = stats_module.analyse(rows, methods)

    text = stats_module.markdown(analysis)

    assert "### Uji Friedman per Metrik" in text
    assert "### Keputusan" in text
    assert "`hierarchical`" in text


def test_report_build_writes_all_artefacts(tmp_path: Path) -> None:
    methods = ["recursive", "hierarchical", "semantic"]
    rows = {
        method: [
            make_row(f"Q{i}", score=score, kind="factual" if i % 2 else "procedural")
            for i in range(1, 7)
        ]
        for method, score in zip(methods, (0.35, 0.75, 0.55), strict=True)
    }
    rows["semantic"].append(make_row("Q99", kind="unanswerable", score=0.0))
    run_dir = write_run(tmp_path, "run", rows)
    out_dir = tmp_path / "out"

    analysis = report.build([run_dir], out_dir=out_dir, methods=methods)

    assert analysis["best"]["method"] == "hierarchical"
    for name in (
        "tables/summary.md",
        "tables/summary.csv",
        "tables/per_type.md",
        "tables/per_type.csv",
        "figures/bar.png",
        "figures/radar.png",
        "figures/boxplot.png",
        "failures.md",
        "summary.md",
        "summary.json",
        "stats.json",
        "stats.md",
    ):
        path = out_dir / name
        assert path.is_file(), name
        assert path.stat().st_size > 0, name

    summary = (out_dir / "summary.md").read_text(encoding="utf-8")
    assert "Laporan Eksperimen" in summary
    assert "Contoh Kegagalan" in summary
    per_type = (out_dir / "tables/per_type.md").read_text(encoding="utf-8")
    assert "procedural" in per_type


def test_failure_examples_skip_unanswerable() -> None:
    rows = {
        "recursive": {
            "Q1": make_row("Q1", score=0.9),
            "Q2": make_row("Q2", score=0.1),
            "Q9": make_row("Q9", kind="unanswerable", score=0.0),
        }
    }
    responses = {"recursive": {"Q2": {"question": "Q?", "answer": "A", "reference": "R"}}}
    failures = report.failure_examples(rows, responses, ["recursive"], per_method=5)
    assert [example["id"] for example in failures["recursive"]] == ["Q2", "Q1"]
    assert failures["recursive"][0]["question"] == "Q?"
