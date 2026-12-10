"""Generate an LLM-assisted draft of the evaluation test set (TASK-09).

The generator never invents ground-truth contexts: it sends numbered verbatim
excerpts and asks the model to cite excerpt ids. Contexts in the draft are
therefore copied from the corpus, which keeps the dataset neutral with respect
to chunking method.

Usage::

    uv run python -m eval.datasets.generate_draft --target 100
    uv run python -m eval.datasets.generate_draft --plan-only --target 20

Outputs (under `ARTIFACTS_DIR`, default `artifacts/`):
    eval/draft/questions_draft.jsonl
    eval/draft/review.csv
    eval/draft/report.md

The researcher fills `validated` in `review.csv`, then runs
`python -m eval.datasets.build_testset`.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import os
import re
from collections import Counter
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from typing import Any

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, ConfigDict, Field

from eval.datasets.excerpt import CorpusDoc, Excerpt, load_corpus_documents
from eval.datasets.pools import Batch, allocate_quotas, build_pools, plan_batches
from eval.datasets.schema import QUESTION_ORDER, UNANSWERABLE_REFERENCE, QuestionType
from rag.config import RAGConfig
from rag.env import load_env
from rag.generation.llm import get_chat_model, message_text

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

TYPE_INSTRUCTIONS: dict[QuestionType, str] = {
    QuestionType.FACTUAL: (
        "Pertanyaan menanyakan SATU fakta eksplisit (angka, batas waktu, syarat, "
        "kewajiban) yang tertulis pada salah satu kutipan. Jawaban harus singkat."
    ),
    QuestionType.PROCEDURAL: (
        "Pertanyaan menanyakan langkah atau prosedur (mis. cara mengajukan cuti, "
        "alur pendaftaran). Jawaban merangkum urutan langkah yang tertulis pada kutipan."
    ),
    QuestionType.MULTI_HOP: (
        "Pertanyaan harus memerlukan penggabungan informasi dari KEDUA kutipan "
        "(dokumen berbeda) untuk satu jawaban terpadu, bukan dua pertanyaan "
        "terpisah. cite minimal dua source_ids dari dokumen berbeda."
    ),
    QuestionType.TABULAR: (
        "Pertanyaan harus dijawab dari baris/kolom pada tabel di kutipan "
        "(mis. tanggal, bobot nilai, konversi). Sebutkan entitas spesifik agar "
        "jawabannya jelas."
    ),
    QuestionType.UNANSWERABLE: (
        "Buat pertanyaan yang terdengar wajar untuk peraturan akademik PENS tetapi "
        "TIDAK dapat dijawab dari kutipan yang diberikan. Pilih detail yang sangat "
        "spesifik dan tidak lazim diatur (nominal biaya, kuota, nomor kontak, "
        "tanggal rapat, durasi orientasi). source_ids harus kosong."
    ),
}


class GeneratedItem(BaseModel):
    """One item returned by the LLM before ground-truth mapping."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    type: QuestionType | None = None
    question: str = Field(min_length=10, max_length=500)
    reference: str = Field(default="", max_length=2000)
    source_ids: list[str] = Field(default_factory=list)
    source_pasal: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class DraftRecord:
    """A generated (or previously written) draft item."""

    id: str
    type: QuestionType
    question: str
    reference: str
    reference_contexts: tuple[str, ...]
    source_docs: tuple[str, ...]
    source_pasal: tuple[str, ...]
    origin: str


def _prompt(batch: Batch) -> str:
    excerpts = "\n\n".join(
        f"[S{index}] dokumen: {excerpt.doc_id} | {excerpt.label}\n{excerpt.text}"
        for index, excerpt in enumerate(batch.excerpts, start=1)
    )
    return f"""Anda membantu menyusun dataset evaluasi RAG untuk peraturan akademik PENS.
Gunakan HANYA kutipan di bawah ini sebagai sumber fakta.

Tugas: buat {batch.n_items} pertanyaan bertipe "{batch.kind.value}".
{TYPE_INSTRUCTIONS[batch.kind]}

Aturan umum:
- Bahasa Indonesia baku; pertanyaan utuh, spesifik, dan tidak menyalin judul kutipan.
- "reference" adalah jawaban ringkas 1-3 kalimat yang hanya bersumber dari kutipan.
- "source_ids" berisi id kutipan pendukung, misalnya ["S1"] atau ["S1", "S2"].
- Untuk tipe unanswerable, "reference" = "{UNANSWERABLE_REFERENCE}" dan source_ids = [].
- Jangan membuat pertanyaan yang jawabannya tidak ada di kutipan, kecuali tipe unanswerable.
- Bila kutipan tidak mendukung tipe yang diminta, lewati dan hasilkan item lebih sedikit.

Balas HANYA JSON dengan bentuk:
{{"items": [{{"type": "{batch.kind.value}", "question": "...",
  "reference": "...", "source_ids": ["S1"]}}]}}

Kutipan:
{excerpts}
"""


def parse_items(payload: str) -> list[GeneratedItem]:
    """Parse a JSON object containing an `items` array, tolerating code fences."""
    text = payload.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("LLM response contains no JSON object")
    data: Any = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("LLM response is not a JSON object")
    raw_items = data.get("items")
    if not isinstance(raw_items, list):
        raise ValueError("LLM response has no 'items' list")
    items: list[GeneratedItem] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        try:
            items.append(GeneratedItem.model_validate(raw))
        except ValueError:
            continue
    return items


def _normalize_question(question: str) -> str:
    text = " ".join(question.split()).strip()
    if text and not text.endswith("?"):
        text = f"{text}?"
    return text


def record_from_item(item: GeneratedItem, batch: Batch) -> DraftRecord | None:
    """Map cited excerpt ids to verbatim contexts, dropping unusable items."""
    question = _normalize_question(item.question)
    if len(question) < 10:
        return None
    reference = " ".join(item.reference.split())
    if batch.kind is not QuestionType.UNANSWERABLE and len(reference) < 10:
        return None
    mapping = {f"S{index}": excerpt for index, excerpt in enumerate(batch.excerpts, start=1)}
    if batch.kind is QuestionType.UNANSWERABLE:
        return DraftRecord(
            id="",
            type=batch.kind,
            question=question,
            reference=UNANSWERABLE_REFERENCE,
            reference_contexts=(),
            source_docs=(),
            source_pasal=(),
            origin=", ".join(f"{excerpt.doc_id} | {excerpt.label}" for excerpt in batch.excerpts),
        )

    seen: set[str] = set()
    cited: list[Excerpt] = []
    for source_id in item.source_ids:
        excerpt = mapping.get(source_id)
        if excerpt is None or excerpt.key in seen:
            continue
        seen.add(excerpt.key)
        cited.append(excerpt)
    if not cited:
        return None
    if batch.kind is QuestionType.MULTI_HOP and len({e.doc_id for e in cited}) < 2:
        return None
    if batch.kind is QuestionType.TABULAR and not any(e.kind == "table" for e in cited):
        return None
    return DraftRecord(
        id="",
        type=batch.kind,
        question=question,
        reference=reference,
        reference_contexts=tuple(excerpt.text for excerpt in cited),
        source_docs=tuple(sorted({excerpt.doc_id for excerpt in cited})),
        source_pasal=tuple(excerpt.label for excerpt in cited),
        origin=", ".join(f"{excerpt.doc_id} | {excerpt.label}" for excerpt in cited),
    )


def _content_text(message: Any) -> str:
    return message_text(message)


async def generate_batch(
    batch: Batch,
    llm: ChatOpenAI,
    *,
    attempts: int = 3,
) -> tuple[list[DraftRecord], str | None]:
    """Ask the model for one batch, retrying transient failures."""
    prompt = _prompt(batch)
    last_error: str | None = None
    for attempt in range(attempts):
        try:
            response = await llm.ainvoke(prompt)
            items = parse_items(_content_text(response))
            records = [
                record for item in items if (record := record_from_item(item, batch)) is not None
            ]
            if records:
                return records[: batch.n_items], None
            last_error = "no usable items in response"
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        if attempt + 1 < attempts:
            await asyncio.sleep(1.5 * (attempt + 1))
    return [], last_error


def _dedupe(records: list[DraftRecord]) -> list[DraftRecord]:
    seen: set[str] = set()
    unique: list[DraftRecord] = []
    for record in records:
        key = _normalize_question(record.question).lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(record)
    return unique


def _load_existing(path: Path) -> list[DraftRecord]:
    if not path.is_file():
        return []
    records: list[DraftRecord] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            raw: dict[str, Any] = json.loads(line)
            try:
                records.append(
                    DraftRecord(
                        id=str(raw["id"]),
                        type=QuestionType(str(raw["type"])),
                        question=str(raw["question"]),
                        reference=str(raw["reference"]),
                        reference_contexts=tuple(str(c) for c in raw["reference_contexts"]),
                        source_docs=tuple(str(d) for d in raw["source_docs"]),
                        source_pasal=tuple(str(p) for p in raw["source_pasal"]),
                        origin=str(raw.get("origin", "")),
                    )
                )
            except (KeyError, ValueError):
                continue
    return records


def _assign_ids(records: list[DraftRecord], target: int) -> list[DraftRecord]:
    quotas = allocate_quotas(target)
    selected: list[DraftRecord] = []
    for kind in QUESTION_ORDER:
        group = [record for record in records if record.type is kind]
        selected.extend(group[: max(quotas[kind], 0)])
    next_number = max((int(record.id[1:]) for record in selected if record.id), default=0)
    assigned: list[DraftRecord] = []
    for record in selected:
        if record.id:
            assigned.append(record)
            continue
        next_number += 1
        assigned.append(replace(record, id=f"Q{next_number:03d}"))
    return sorted(assigned, key=lambda record: record.id)


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def _write_outputs(
    out_dir: Path,
    records: list[DraftRecord],
    *,
    model: str,
    target: int,
    corpus_path: Path,
    failures: Counter[str],
) -> None:
    jsonl = "".join(
        json.dumps(
            {
                "id": record.id,
                "type": record.type.value,
                "question": record.question,
                "reference": record.reference,
                "reference_contexts": list(record.reference_contexts),
                "source_docs": list(record.source_docs),
                "source_pasal": list(record.source_pasal),
                "origin": record.origin,
                "validated": False,
            },
            ensure_ascii=False,
        )
        + "\n"
        for record in records
    )
    _write_atomic(out_dir / "questions_draft.jsonl", jsonl)

    rows: list[dict[str, str]] = []
    for record in records:
        rows.append(
            {
                "id": record.id,
                "type": record.type.value,
                "question": record.question,
                "reference": record.reference,
                "reference_contexts": json.dumps(
                    list(record.reference_contexts), ensure_ascii=False
                ),
                "source_docs": json.dumps(list(record.source_docs), ensure_ascii=False),
                "source_pasal": json.dumps(list(record.source_pasal), ensure_ascii=False),
                "split": "",
                "validated": "false",
                "notes": "",
            }
        )
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=REVIEW_COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
    _write_atomic(out_dir / "review.csv", buffer.getvalue())

    counts = Counter(record.type for record in records)
    quotas = allocate_quotas(target)
    lines = [
        "# Laporan Draf Dataset Uji (TASK-09)",
        "",
        f"- Dibuat: {datetime.now(UTC).isoformat(timespec='seconds')}",
        f"- Model draf: `{model}`",
        f"- Target: **{target}** item",
        f"- Draf terkumpul: **{len(records)}** item",
        f"- Sumber korpus: `{corpus_path}`",
        f"- `documents.jsonl` sha256: `{hashlib.sha256(corpus_path.read_bytes()).hexdigest()}`",
        "",
        "## Proporsi per Tipe",
        "",
        "| Tipe | Target | Draf | Status |",
        "|---|---:|---:|---|",
    ]
    for kind in QUESTION_ORDER:
        status = "ok" if counts[kind] >= quotas[kind] else "kurang"
        lines.append(f"| `{kind.value}` | {quotas[kind]} | {counts[kind]} | {status} |")
    lines.extend(
        [
            "",
            "- Dokumen sumber unik: "
            f"**{len({doc for record in records for doc in record.source_docs})}**",
            f"- Batch gagal/tanpa item: **{sum(failures.values())}**",
            "",
            "## Cara Review",
            "",
            "1. Buka `review.csv` dan periksa `question`, `reference`, serta `reference_contexts`.",
            "2. Koreksi teks bila perlu; isi `notes` untuk catatan.",
            "3. Set `validated=true` hanya untuk item yang benar dan didukung kutipan.",
            "4. Untuk tipe `unanswerable`, pastikan jawabannya memang tidak ada di korpus.",
            "5. Jalankan `uv run python -m eval.datasets.build_testset` setelah review.",
            "",
            "Draf ini belum divalidasi manusia dan tidak boleh dipakai untuk run akhir.",
        ]
    )
    if failures:
        lines.extend(["", "## Kegagalan Batch", ""])
        for message, count in failures.most_common():
            lines.append(f"- {count}x {message}")
    _write_atomic(out_dir / "report.md", "\n".join(lines) + "\n")


def _plan_payload(batches: list[Batch]) -> list[dict[str, Any]]:
    return [
        {
            "kind": batch.kind.value,
            "n_items": batch.n_items,
            "excerpts": [
                {"doc_id": excerpt.doc_id, "label": excerpt.label, "kind": excerpt.kind}
                for excerpt in batch.excerpts
            ],
        }
        for batch in batches
    ]


def build_parser() -> argparse.ArgumentParser:
    config = RAGConfig()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--corpus",
        type=Path,
        default=config.corpus_dir / "documents.jsonl",
        help="Normalized corpus JSONL (default: artifacts/corpus/documents.jsonl)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=config.artifacts_dir / "eval" / "draft",
        help="Output directory for drafts",
    )
    parser.add_argument("--target", type=int, default=100, help="Number of draft items")
    parser.add_argument(
        "--model",
        default=None,
        help="Drafting model (default: $EVAL_LLM_MODEL or $LLM_MODEL)",
    )
    parser.add_argument("--seed", type=int, default=42, help="Sampling seed")
    parser.add_argument("--concurrency", type=int, default=3, help="Parallel LLM calls")
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="Write plan.json and exit without calling the LLM",
    )
    parser.add_argument(
        "--max-batches",
        type=int,
        default=None,
        help="Limit the number of batches (smoke tests)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Ignore an existing draft instead of continuing it",
    )
    return parser


async def _run(args: argparse.Namespace) -> int:
    corpus_path: Path = args.corpus
    out_dir: Path = args.out
    if not corpus_path.is_file():  # noqa: ASYNC240 - one-off CLI check
        print(f"Korpus tidak ditemukan: {corpus_path}")
        print("Jalankan `uv run python -m rag.cli normalize` lebih dulu.")
        return 1

    documents: list[CorpusDoc] = load_corpus_documents(corpus_path)
    pools = build_pools(documents, seed=args.seed)
    batches = plan_batches(pools, args.target)
    if args.max_batches is not None:
        batches = batches[: args.max_batches]
    print(
        f"Rencana: {len(batches)} batch untuk target {args.target} item "
        f"({len(pools.pasal)} kutipan pasal/bagian, {len(pools.tables)} tabel, "
        f"{len(pools.multi_hop_pairs)} pasangan multi-hop)"
    )
    out_dir.mkdir(parents=True, exist_ok=True)  # noqa: ASYNC240 - one-off CLI setup
    _write_atomic(
        out_dir / "plan.json",
        json.dumps(_plan_payload(batches), ensure_ascii=False, indent=2) + "\n",
    )
    if args.plan_only:
        print(f"Plan ditulis ke {out_dir / 'plan.json'}")
        return 0

    existing = [] if args.force else _load_existing(out_dir / "questions_draft.jsonl")
    if existing:
        print(f"Melanjutkan draf yang ada: {len(existing)} item")

    model = args.model or os.environ.get("EVAL_LLM_MODEL", "").strip() or RAGConfig().llm_model
    config = RAGConfig().model_copy(update={"llm_model": model})
    llm = get_chat_model(config)
    print(f"Model draf: {model}; konkurensi: {args.concurrency}")

    semaphore = asyncio.Semaphore(max(1, args.concurrency))

    async def limited(batch: Batch) -> tuple[list[DraftRecord], str | None]:
        async with semaphore:
            return await generate_batch(batch, llm)

    results = await asyncio.gather(*(limited(batch) for batch in batches))
    generated = [record for records, _ in results for record in records]
    failures = Counter(error for _, error in results if error)
    print(f"Selesai: {len(generated)} item valid dari {len(batches)} batch")

    combined = _dedupe([*existing, *generated])
    final = _assign_ids(combined, args.target)
    _write_outputs(
        out_dir,
        final,
        model=model,
        target=args.target,
        corpus_path=corpus_path,
        failures=failures,
    )
    counts = Counter(record.type for record in final)
    quotas = allocate_quotas(args.target)
    print(f"Draf ditulis: {len(final)} item → {out_dir}")
    for kind in QUESTION_ORDER:
        print(f"  {kind.value:<12} {counts[kind]:>3} / {quotas[kind]}")
    print("Review `review.csv`, set validated=true, lalu jalankan build_testset.")
    return 0 if len(final) >= args.target * 0.8 else 2


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    load_env()
    args = build_parser().parse_args(argv)
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
