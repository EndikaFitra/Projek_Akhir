"""Turn the reviewed draft CSV into `testset_v1.jsonl` (TASK-09).

Only rows with `validated=true` are kept. Splits are stratified per question type
(20% dev / 80% test by default) with a fixed seed. The final JSONL is validated
against `eval.datasets.schema.QuestionItem` before it is written.

Usage::

    uv run python -m eval.datasets.build_testset
    uv run python -m eval.datasets.build_testset --allow-partial --dev-ratio 0.2
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from eval.datasets.schema import (
    QUESTION_ORDER,
    TYPE_PROPORTIONS,
    QuestionItem,
    QuestionType,
    Split,
)
from rag.config import RAGConfig
from rag.env import load_env

REVIEW_COLUMNS = (
    "id",
    "type",
    "question",
    "reference",
    "reference_contexts",
    "source_docs",
    "source_pasal",
    "split",
    "validated",
    "notes",
)


@dataclass(frozen=True)
class BuildResult:
    """Outcome of reading and validating the review CSV."""

    items: list[QuestionItem]
    errors: list[str]
    n_unvalidated: int
    n_rows: int


def _truthy(raw: str) -> bool:
    return raw.strip().lower() in {"1", "true", "yes", "y", "ya"}


def _parse_list(raw: str) -> list[str]:
    """Parse a JSON array, a `||`-separated list, or a single string."""
    text = raw.strip()
    if not text:
        return []
    if text.startswith("["):
        decoded: Any = None
        try:
            decoded = json.loads(text)
        except json.JSONDecodeError:
            decoded = None
        if isinstance(decoded, list):
            return [str(value).strip() for value in decoded if str(value).strip()]
    if "||" in text:
        return [part.strip() for part in text.split("||") if part.strip()]
    return [text]


def read_review(path: Path) -> list[dict[str, str]]:
    """Read the review CSV, raising `ValueError` on missing columns."""
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"CSV kosong: {path}")
        missing = [column for column in REVIEW_COLUMNS if column not in reader.fieldnames]
        if missing:
            raise ValueError(f"Kolom wajib hilang: {', '.join(missing)}")
        return [dict(row) for row in reader]


def build_items(
    rows: list[dict[str, str]],
    *,
    dev_ratio: float = 0.2,
    seed: int = 42,
    keep_split: bool = False,
) -> BuildResult:
    """Validate review rows and assign a stratified split."""
    errors: list[str] = []
    parsed: list[QuestionItem] = []
    seen_questions: dict[str, int] = {}
    seen_ids: set[str] = set()
    counter = 0
    n_unvalidated = 0

    for line_number, row in enumerate(rows, start=2):
        if not _truthy(row.get("validated", "")):
            n_unvalidated += 1
            continue
        counter += 1
        raw_id = (row.get("id") or "").strip()
        item_id = raw_id or f"Q{counter:03d}"
        if item_id in seen_ids:
            errors.append(f"baris {line_number}: id duplikat {item_id}")
            continue
        try:
            item_type = QuestionType((row.get("type") or "").strip().lower())
        except ValueError:
            errors.append(
                f"baris {line_number}: tipe tidak dikenal {(row.get('type') or '').strip()!r}"
            )
            continue
        question = " ".join((row.get("question") or "").split())
        key = question.lower()
        if key and key in seen_questions:
            errors.append(
                f"baris {line_number}: pertanyaan duplikat dengan baris {seen_questions[key]}"
            )
            continue
        split = Split.TEST
        if keep_split:
            raw_split = (row.get("split") or "").strip().lower()
            if raw_split in {Split.DEV.value, Split.TEST.value}:
                split = Split(raw_split)
        try:
            item = QuestionItem(
                id=item_id,
                split=split,
                type=item_type,
                question=question,
                reference=" ".join((row.get("reference") or "").split()),
                reference_contexts=_parse_list(row.get("reference_contexts", "")),
                source_docs=_parse_list(row.get("source_docs", "")),
                source_pasal=_parse_list(row.get("source_pasal", "")),
                validated=True,
            )
        except ValidationError as exc:
            reasons = "; ".join(
                f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
                for error in exc.errors()
            )
            errors.append(f"baris {line_number}: {reasons}")
            continue
        parsed.append(item)
        seen_questions[key] = line_number
        seen_ids.add(item_id)

    if not keep_split:
        parsed = assign_splits(parsed, dev_ratio=dev_ratio, seed=seed)
    parsed.sort(key=lambda item: item.id)
    return BuildResult(
        items=parsed,
        errors=errors,
        n_unvalidated=n_unvalidated,
        n_rows=len(rows),
    )


def assign_splits(
    items: list[QuestionItem],
    *,
    dev_ratio: float = 0.2,
    seed: int = 42,
) -> list[QuestionItem]:
    """Stratified dev/test split per question type, deterministic for a seed."""
    by_type: dict[QuestionType, list[QuestionItem]] = defaultdict(list)
    for item in items:
        by_type[item.type].append(item)

    assigned: list[QuestionItem] = []
    for kind in QUESTION_ORDER:
        group = sorted(by_type.get(kind, []), key=lambda item: item.id)
        if not group:
            continue
        rng = random.Random(f"{seed}:{kind.value}")
        rng.shuffle(group)
        n_dev = 0
        if len(group) >= 2:
            n_dev = max(1, round(len(group) * dev_ratio))
            n_dev = min(n_dev, len(group) - 1)
        for index, item in enumerate(group):
            split = Split.DEV if index < n_dev else Split.TEST
            assigned.append(item.model_copy(update={"split": split}))
    assigned.sort(key=lambda item: item.id)
    return assigned


def write_testset(path: Path, items: list[QuestionItem]) -> None:
    """Write one validated item per line, atomically."""
    payload = "".join(
        json.dumps(item.model_dump(mode="json"), ensure_ascii=False) + "\n" for item in items
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(path)


def render_report(result: BuildResult, *, out_path: Path, min_items: int) -> str:
    """Markdown report with proportions and split counts."""
    total = len(result.items)
    counts = Counter(item.type for item in result.items)
    split_counts = Counter((item.type, item.split) for item in result.items)
    lines = [
        "# Laporan Dataset Uji (TASK-09)",
        "",
        f"- Dibuat: {datetime.now(UTC).isoformat(timespec='seconds')}",
        f"- Baris review: **{result.n_rows}**",
        f"- Baris belum tervalidasi (dilewati): **{result.n_unvalidated}**",
        f"- Item valid: **{total}** (minimal {min_items})",
        f"- Baris bermasalah: **{len(result.errors)}**",
        f"- Output: `{out_path}`",
        "",
        "## Proporsi per Tipe",
        "",
        "| Tipe | Target proporsi | Item | Dev | Test | Status |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for kind in QUESTION_ORDER:
        expected = round(total * TYPE_PROPORTIONS[kind]) if total else 0
        status = "ok" if counts[kind] >= expected else "kurang"
        lines.append(
            f"| `{kind.value}` | {TYPE_PROPORTIONS[kind]:.0%} | {counts[kind]} | "
            f"{split_counts[(kind, Split.DEV)]} | {split_counts[(kind, Split.TEST)]} | {status} |"
        )
    n_dev = sum(1 for item in result.items if item.split is Split.DEV)
    n_test = total - n_dev
    lines.extend(
        [
            "",
            f"- Split total: **dev {n_dev} / test {n_test}**",
            "- Dokumen sumber unik: "
            f"**{len({doc for item in result.items for doc in item.source_docs})}**",
        ]
    )
    if total < min_items:
        lines.append(
            f"- **BELUM MEMENUHI AC:** butuh ≥ {min_items} item tervalidasi "
            f"(target 100). Output tidak ditulis kecuali `--allow-partial`."
        )
    if result.errors:
        lines.extend(["", "## Kesalahan", ""])
        lines.extend(f"- {error}" for error in result.errors)
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    config = RAGConfig()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--review",
        type=Path,
        default=config.artifacts_dir / "eval" / "draft" / "review.csv",
        help="Reviewed CSV produced by generate_draft",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent / "testset_v1.jsonl",
        help="Final test-set JSONL",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=config.artifacts_dir / "eval" / "testset_report.md",
        help="Markdown report path",
    )
    parser.add_argument("--dev-ratio", type=float, default=0.2, help="Dev split ratio")
    parser.add_argument("--seed", type=int, default=42, help="Split seed")
    parser.add_argument(
        "--keep-split",
        action="store_true",
        help="Use the split column instead of assigning a stratified split",
    )
    parser.add_argument(
        "--min-items",
        type=int,
        default=60,
        help="Minimum validated items required to write the test set",
    )
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="Write the test set even below --min-items",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    load_env()
    args = build_parser().parse_args(argv)
    review_path: Path = args.review
    out_path: Path = args.out
    report_path: Path = args.report
    if not review_path.is_file():
        print(f"Review CSV tidak ditemukan: {review_path}")
        print("Jalankan `uv run python -m eval.datasets.generate_draft` lebih dulu.")
        return 1

    rows = read_review(review_path)
    result = build_items(
        rows,
        dev_ratio=args.dev_ratio,
        seed=args.seed,
        keep_split=args.keep_split,
    )
    report = render_report(result, out_path=out_path, min_items=args.min_items)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report, encoding="utf-8")

    print(f"Baris review       : {result.n_rows}")
    print(f"Belum tervalidasi  : {result.n_unvalidated}")
    print(f"Item valid         : {len(result.items)}")
    print(f"Kesalahan          : {len(result.errors)}")
    for error in result.errors[:10]:
        print(f"  - {error}")
    print(f"Laporan            : {report_path}")

    if result.errors:
        print("Perbaiki baris bermasalah lalu jalankan ulang.")
        return 1
    if len(result.items) < args.min_items and not args.allow_partial:
        print(
            f"Belum mencapai minimal {args.min_items} item tervalidasi; "
            "output tidak ditulis. Gunakan --allow-partial untuk pratinjau."
        )
        return 2

    write_testset(out_path, result.items)
    print(f"Test set ditulis   : {out_path} ({len(result.items)} item)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
