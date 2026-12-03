"""Unit tests for experiment summary parsing (no database, no RAGAS)."""

import json
from pathlib import Path

import pytest

from app.core.errors import ApiError, NotFoundError
from app.services.evaluations import (
    _number,
    aggregate,
    load_summary,
    parse_summary_csv,
    parse_summary_json,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.81, 0.81),
        (1, 1.0),
        ("0,81 ± 0,02", 0.81),
        ("0.75", 0.75),
        ("n/a", None),
        ("", None),
        (None, None),
        (True, None),
    ],
)
def test_number_parses_scores(value: object, expected: float | None) -> None:
    assert _number(value) == expected


def test_parse_summary_json_normalizes_methods() -> None:
    summary = parse_summary_json(
        {
            "recursive": {"context_precision": 0.7, "faithfulness": "0,81 ± 0,02"},
            "hierarchical": {"context_precision": "n/a", "faithfulness": 0.9},
            "catatan": "bukan metrik",
        }
    )

    assert summary == {
        "recursive": {"context_precision": 0.7, "faithfulness": 0.81},
        "hierarchical": {"faithfulness": 0.9},
    }


def test_parse_summary_json_unwraps_methods_key() -> None:
    summary = parse_summary_json({"methods": {"semantic": {"faithfulness": 0.88}}})

    assert summary == {"semantic": {"faithfulness": 0.88}}


def test_parse_summary_json_rejects_non_object() -> None:
    with pytest.raises(ApiError) as excinfo:
        parse_summary_json([1, 2])

    assert excinfo.value.code == "INVALID_SUMMARY"


def test_parse_summary_csv_uses_the_method_column(tmp_path: Path) -> None:
    path = tmp_path / "summary.csv"
    path.write_text(
        "method,context_precision,faithfulness,notes\n"
        "recursive,0.70,0.81,baseline\n"
        "hierarchical,0.82 ± 0.01,0.90,\n",
        encoding="utf-8",
    )

    summary = parse_summary_csv(path)

    assert summary == {
        "recursive": {"context_precision": 0.7, "faithfulness": 0.81},
        "hierarchical": {"context_precision": 0.82, "faithfulness": 0.9},
    }


def test_parse_summary_csv_requires_a_method_column(tmp_path: Path) -> None:
    path = tmp_path / "summary.csv"
    path.write_text("algo,faithfulness\nrecursive,0.8\n", encoding="utf-8")

    with pytest.raises(ApiError) as excinfo:
        parse_summary_csv(path)

    assert excinfo.value.code == "INVALID_SUMMARY"


def test_load_summary_prefers_json_and_reports_missing_files(tmp_path: Path) -> None:
    (tmp_path / "summary.json").write_text(
        json.dumps({"recursive": {"faithfulness": 0.8}}), encoding="utf-8"
    )
    (tmp_path / "summary.csv").write_text("method,faithfulness\nrecursive,0.1\n", encoding="utf-8")

    assert load_summary(tmp_path) == {"recursive": {"faithfulness": 0.8}}

    empty = tmp_path / "kosong"
    empty.mkdir()
    with pytest.raises(NotFoundError):
        load_summary(empty)


def test_load_summary_rejects_broken_json(tmp_path: Path) -> None:
    (tmp_path / "summary.json").write_text("{tidak valid", encoding="utf-8")

    with pytest.raises(ApiError) as excinfo:
        load_summary(tmp_path)

    assert excinfo.value.code == "INVALID_SUMMARY"


def test_aggregate_computes_per_method_means() -> None:
    summary = aggregate(
        [
            {"method": "recursive", "metrics": {"faithfulness": 0.8}, "message_id": "a"},
            {"method": "recursive", "metrics": {"faithfulness": 0.9}, "message_id": "b"},
            {"method": "semantic", "metrics": {"faithfulness": 0.7}, "message_id": "c"},
            {"method": "semantic", "metrics": {}, "message_id": "d"},
        ]
    )

    assert summary == {
        "recursive": {"faithfulness": 0.85},
        "semantic": {"faithfulness": 0.7},
    }
