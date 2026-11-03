"""QA report (`artifacts/corpus/report.md`, Bahasa Indonesia) for a corpus build."""

from collections import Counter
from collections.abc import Sequence
from typing import TYPE_CHECKING

from rag.corpus.dedup import DuplicatePair

if TYPE_CHECKING:
    from rag.corpus.build import BuildResult

_NO_CATEGORY = "(tanpa kategori)"


def _cell(value: object) -> str:
    """Escape a value for use inside a markdown table cell."""
    return str(value).replace("|", "\\|").replace("\n", " ")


def _table(headers: list[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    lines.extend("| " + " | ".join(_cell(v) for v in row) + " |" for row in rows)
    return lines


def _best_pair(result: "BuildResult", member: str, canonical: str) -> DuplicatePair | None:
    """Pair linking `member` to `canonical` if any, else its highest-scoring pair."""
    best: DuplicatePair | None = None
    for pair in result.dedup.pairs:
        if member not in (pair.doc_a, pair.doc_b):
            continue
        if canonical in (pair.doc_a, pair.doc_b):
            return pair
        if best is None or pair.score > best.score:
            best = pair
    return best


def render_report(result: "BuildResult") -> str:
    """Render the QA report for a build result.

    Args:
        result: Output of `build_corpus()` (before or after writing files).

    Returns:
        Markdown text.
    """
    docs = result.documents
    records = result.records
    out: list[str] = ["# Laporan QA Korpus (TASK-02)", ""]

    # Ringkasan
    out += [
        "## Ringkasan",
        "",
        f"- Berkas sumber: **{result.n_source_files}** (`{result.source_dir}`)",
        f"- Dokumen berhasil dinormalisasi: **{len(docs)}**",
        f"- Dokumen peraturan (≥ 1 Pasal): **{result.n_regulation}**",
        f"- Dokumen duplikat (`duplicate_of` terisi): **{result.n_duplicates}** "
        f"dalam **{len(result.dedup.clusters)}** klaster",
        f"- Dokumen gagal: **{len(result.failures)}**",
        f"- `corpus_digest`: `{result.corpus_digest}`",
        f"- Dibuat: {result.created_at}",
        "",
    ]

    # Per kategori
    counts = Counter(d.category or _NO_CATEGORY for d in docs)
    regs = Counter(d.category or _NO_CATEGORY for d in docs if d.is_regulation)
    dups = Counter(d.category or _NO_CATEGORY for d in docs if d.duplicate_of)
    out += ["## Dokumen per Kategori", ""]
    out += _table(
        ["Kategori", "Dokumen", "Peraturan", "Duplikat"],
        [[c, counts[c], regs[c], dups[c]] for c in sorted(counts)]
        + [["**Total**", len(docs), result.n_regulation, result.n_duplicates]],
    )
    out.append("")

    # Dokumen peraturan
    reg_ids = {d.doc_id for d in docs if d.is_regulation}
    reg_records = [r for r in records if r.doc_id in reg_ids]
    out += ["## Dokumen Peraturan", ""]
    if reg_records:
        out += _table(
            ["doc_id", "BAB", "Pasal", "Pasal disisipkan", "Loncatan Pasal"],
            [
                [
                    f"`{r.doc_id}`",
                    r.stats.bab_count,
                    len(r.stats.pasal_numbers),
                    len(r.stats.inferred_pasal),
                    ", ".join(r.stats.pasal_gaps) or "-",
                ]
                for r in reg_records
            ],
        )
    else:
        out.append("_Tidak ada dokumen dengan heading Pasal._")
    out.append("")

    # Rekonstruksi bermasalah
    gap_records = [r for r in records if r.stats.pasal_gaps]
    out += [
        "## Dokumen dengan Loncatan Pasal / Rekonstruksi Gagal",
        "",
        "Loncatan nomor Pasal yang tidak dapat diselesaikan normalisasi; perlu dicek manual.",
        "",
    ]
    if gap_records or result.failures:
        out += _table(
            ["Dokumen", "Masalah"],
            [[f"`{r.doc_id}`", "loncatan " + ", ".join(r.stats.pasal_gaps)] for r in gap_records]
            + [[f"`{f.source_file}`", f"gagal diproses: {f.error}"] for f in result.failures],
        )
    else:
        out.append("_Tidak ada._")
    out.append("")

    # Pasal disisipkan
    inferred = [r for r in records if r.stats.inferred_pasal]
    out += [
        "## Pasal yang Disisipkan (Inferensi)",
        "",
        "Heading Pasal berikut tidak ada di sumber dan disisipkan berdasarkan aturan "
        "penomoran ayat (PRD D6). **Peneliti wajib mencocokkan dengan PDF asli.**",
        "",
    ]
    if inferred:
        out += _table(
            ["doc_id", "Pasal"],
            [[f"`{r.doc_id}`", ", ".join(r.stats.inferred_pasal)] for r in inferred],
        )
    else:
        out.append("_Tidak ada._")
    out.append("")

    # Duplikat
    out += [
        "## Klaster Duplikat",
        "",
        "Kanonik = teks ternormalisasi terpanjang (seri → `doc_id` terkecil). "
        "Anggota lain mendapat `duplicate_of` = kanonik dan tidak diindeks (PRD D3).",
        "",
    ]
    if result.dedup.clusters:
        for i, cluster in enumerate(result.dedup.clusters, start=1):
            out.append(f"### Klaster {i} — kanonik `{cluster.canonical}`")
            out.append("")
            rows: list[list[object]] = []
            for member in cluster.members:
                if member == cluster.canonical:
                    continue
                pair = _best_pair(result, member, cluster.canonical)
                if pair is None:  # pragma: no cover - every member has ≥ 1 pair
                    continue
                other = pair.doc_b if pair.doc_a == member else pair.doc_a
                rows.append(
                    [
                        f"`{member}`",
                        f"`{other}`",
                        "persis" if pair.kind == "exact" else "mirip (Jaccard)",
                        f"{pair.score:.4f}",
                    ]
                )
            out += _table(["Duplikat", "Cocok dengan", "Jenis", "Skor"], rows)
            out.append("")
    else:
        out += ["_Tidak ada duplikat._", ""]

    # Peringatan UTF-8
    replaced = [r for r in records if r.replacements]
    out += ["## Peringatan UTF-8", ""]
    if replaced:
        out += _table(
            ["doc_id", "Karakter diganti (U+FFFD)"],
            [[f"`{r.doc_id}`", r.replacements] for r in replaced],
        )
    else:
        out.append("_Semua berkas valid UTF-8._")
    out.append("")

    # Gagal
    out += ["## Dokumen Gagal", ""]
    if result.failures:
        out += _table(
            ["Berkas", "Galat"], [[f"`{f.source_file}`", f.error] for f in result.failures]
        )
    else:
        out.append("_Tidak ada._")
    out.append("")

    # Peringatan lain
    if result.warnings:
        out += ["## Peringatan Lain", ""]
        out += [f"- {w}" for w in result.warnings]
        out.append("")

    return "\n".join(out)
