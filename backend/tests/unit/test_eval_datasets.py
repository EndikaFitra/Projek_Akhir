"""Tests for the evaluation dataset tooling (TASK-09)."""

import json
from pathlib import Path

import pytest

from eval.datasets.build_testset import build_items, write_testset
from eval.datasets.excerpt import CorpusDoc, Excerpt, extract_excerpts
from eval.datasets.generate_draft import (
    Batch,
    GeneratedItem,
    parse_items,
    record_from_item,
)
from eval.datasets.pools import allocate_quotas, build_pools, plan_batches
from eval.datasets.schema import QuestionItem, QuestionType, Split

BODY = (
    "Mahasiswa yang akan mengajukan cuti akademik wajib mengisi formulir, "
    "mendapat persetujuan dosen wali, dan menyerahkannya ke bagian akademik "
    "sebelum batas waktu yang ditetapkan. Ketentuan ini berlaku untuk seluruh "
    "program studi di lingkungan perguruan tinggi."
)
BODY_ALT = (
    "Penerima beasiswa wajib menyelesaikan kewajiban akademik, mengikuti "
    "monitoring evaluasi, dan menyerahkan laporan akhir kepada koordinator "
    "kemahasiswaan. Penerima yang mengajukan cuti tetap menerima pembinaan."
)
BODY_ETHICS = (
    "Dosen dan tenaga kependidikan menjunjung integritas, menghindari konflik "
    "kepentingan, serta menjaga kerahasiaan informasi institusi. Cuti akademik "
    "tidak mengubah kewajiban etik; pelanggaran ditangani komite etik."
)


def _doc(
    doc_id: str,
    *,
    regulation: bool = True,
    pasal: int = 6,
    table: bool = False,
    body: str = BODY,
) -> CorpusDoc:
    lines = ["# BAB I KETENTUAN UMUM"]
    for number in range(1, pasal + 1):
        lines.extend([f"#### Pasal {number} Ketentuan {number}", body])
    if table:
        lines.extend(
            [
                "## Tabel Kalender",
                "| No | Kegiatan | Tanggal |",
                "|---|---|---|",
                "| 1 | Pengisian FRS | 1 September |",
                "| 2 | Perkuliahan | 8 September |",
                "| 3 | Ujian akhir | 20 Desember |",
            ]
        )
    return CorpusDoc(
        doc_id=doc_id,
        title=doc_id,
        category="04_Peraturan Direktur & Peraturan Internal",
        is_regulation=regulation,
        markdown="\n".join(lines),
        year=2024,
    )


def test_extract_pasal_and_table_excerpts() -> None:
    excerpts = extract_excerpts(_doc("peraturan-akademik-2024", pasal=3, table=True))
    pasal = [excerpt for excerpt in excerpts if excerpt.kind == "pasal"]
    tables = [excerpt for excerpt in excerpts if excerpt.kind == "table"]
    assert len(pasal) == 3
    assert pasal[0].label.startswith("Pasal 1")
    assert pasal[0].text.startswith("#### Pasal 1")
    assert len(tables) == 1
    assert "Pengisian FRS" in tables[0].text
    assert tables[0].doc_id == "peraturan-akademik-2024"


def test_extract_heading_sections_for_non_regulation() -> None:
    doc = _doc("kalender", regulation=False, pasal=1, table=False)
    excerpts = extract_excerpts(doc)
    assert excerpts
    assert all(excerpt.kind == "section" for excerpt in excerpts)


def test_allocate_quotas_scales_with_target() -> None:
    assert allocate_quotas(100) == {
        QuestionType.FACTUAL: 40,
        QuestionType.PROCEDURAL: 20,
        QuestionType.MULTI_HOP: 20,
        QuestionType.TABULAR: 10,
        QuestionType.UNANSWERABLE: 10,
    }
    assert sum(allocate_quotas(37).values()) == 37
    assert allocate_quotas(0) == {kind: 0 for kind in QuestionType}


def test_plan_batches_covers_all_types() -> None:
    documents = [
        _doc("peraturan-akademik-2024", pasal=8, table=True),
        _doc("statuta-pens-2", pasal=8, body=BODY_ALT),
        _doc("2-kode-etik-mahasiswa-8-fix", pasal=8, body=BODY_ETHICS),
    ]
    pools = build_pools(documents, seed=7)
    assert pools.pasal
    assert pools.tables
    assert pools.multi_hop_pairs
    batches = plan_batches(pools, target=10)
    assert {batch.kind for batch in batches} == set(QuestionType)
    assert sum(batch.n_items for batch in batches) >= 10


def test_parse_items_tolerates_fences_and_bad_rows() -> None:
    payload = """```json
    {"items": [
      {"type": "factual", "question": "Berapa masa studi maksimal?",
       "reference": "Tujuh tahun.", "source_ids": ["S1"]},
      {"type": "factual", "question": "pendek", "reference": "x", "source_ids": []}
    ]}
    ```"""
    items = parse_items(payload)
    assert len(items) == 1
    assert items[0].question == "Berapa masa studi maksimal?"


def test_parse_items_rejects_non_json() -> None:
    with pytest.raises(ValueError):
        parse_items("Maaf, saya tidak bisa membantu.")


def _excerpt(doc_id: str, label: str) -> Excerpt:
    return Excerpt(
        doc_id=doc_id,
        title=doc_id,
        category="04_Peraturan Direktur & Peraturan Internal",
        label=label,
        text=BODY,
        kind="pasal",
    )


def test_record_from_item_maps_verbatim_contexts() -> None:
    first = _excerpt("peraturan-akademik-2024", "Pasal 1")
    second = _excerpt("kalender-akademik", "Pasal 2")
    batch = Batch(QuestionType.MULTI_HOP, (first, second), 2)
    item = GeneratedItem(
        question="Bagaimana prosedur cuti dan kapan batas waktunya?",
        reference="Mengisi formulir dan menyerahkan sebelum batas waktu.",
        source_ids=["S1", "S2"],
    )
    record = record_from_item(item, batch)
    assert record is not None
    assert record.reference_contexts == (BODY, BODY)
    assert record.source_docs == ("kalender-akademik", "peraturan-akademik-2024")
    assert record.source_pasal == ("Pasal 1", "Pasal 2")


def test_record_from_item_drops_single_document_multi_hop() -> None:
    first = _excerpt("peraturan-akademik-2024", "Pasal 1")
    batch = Batch(QuestionType.MULTI_HOP, (first,), 2)
    item = GeneratedItem(
        question="Bagaimana prosedur cuti akademik di PENS?",
        reference="Mengisi formulir dan menyerahkan sebelum batas waktu.",
        source_ids=["S1"],
    )
    assert record_from_item(item, batch) is None


def _row(
    item_id: str,
    kind: QuestionType,
    *,
    validated: bool = True,
    question: str | None = None,
) -> dict[str, str]:
    return {
        "id": item_id,
        "type": kind.value,
        "question": question or f"Bagaimana ketentuan {item_id} menurut peraturan?",
        "reference": "Ketentuan diatur pada pasal terkait.",
        "reference_contexts": json.dumps([BODY]),
        "source_docs": json.dumps(["peraturan-akademik-2024"]),
        "source_pasal": json.dumps(["Pasal 1"]),
        "split": "",
        "validated": "true" if validated else "false",
        "notes": "",
    }


def test_build_items_filters_unvalidated_and_assigns_stratified_split() -> None:
    rows = []
    counter = 1
    for kind in QuestionType:
        rows.append(_row(f"Q{counter:03d}", kind))
        counter += 1
        rows.append(_row(f"Q{counter:03d}", kind))
        counter += 1
    rows[0]["validated"] = "false"
    result = build_items(rows, dev_ratio=0.2, seed=3)
    assert result.errors == []
    assert result.n_unvalidated == 1
    assert len(result.items) == 9
    for kind in QuestionType:
        group = [item for item in result.items if item.type is kind]
        if len(group) >= 2:
            assert any(item.split is Split.DEV for item in group)
            assert any(item.split is Split.TEST for item in group)


def test_build_items_reports_schema_and_duplicate_errors() -> None:
    first = _row("Q001", QuestionType.FACTUAL)
    duplicate_question = _row("Q002", QuestionType.PROCEDURAL, question=first["question"])
    missing_context = _row("Q003", QuestionType.TABULAR)
    missing_context["reference_contexts"] = "[]"
    duplicate_id = _row("Q001", QuestionType.FACTUAL, question="Pertanyaan lain?")

    result = build_items([first, duplicate_question, missing_context, duplicate_id])
    assert len(result.items) == 1
    assert len(result.errors) == 3
    assert any("duplikat" in error for error in result.errors)
    assert any("reference context" in error for error in result.errors)


def test_write_testset_round_trips_schema(tmp_path: Path) -> None:
    result = build_items([_row("Q001", QuestionType.FACTUAL)])
    assert result.items
    output = tmp_path / "testset.jsonl"
    write_testset(output, result.items)
    line = output.read_text(encoding="utf-8").strip()
    item = QuestionItem.model_validate_json(line)
    assert item.validated is True
    assert item.split is Split.TEST
    assert item.reference_contexts == [BODY]
