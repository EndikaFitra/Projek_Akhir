# TASK-02 · Normalisasi korpus

**Status:** selesai · **Branch:** `feat/TASK-02-corpus` · **Tanggal:** 2026-11-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `rag/corpus/types.py` | Kontrak: `NormalizedText`, `NormalizationStats`, `CorpusDocument` (skema JSONL, DATA_CORPUS § 3) |
| `rag/corpus/loader.py` | Membaca `data/documents/*.md` (UTF-8, byte rusak diganti dan dihitung) |
| `rag/corpus/metadata.py` | Join `data/manifest.json` (stem), kategori dari `data/documents_by_type/` (rekursif, nama folder teratas), `doc_id` slug unik, judul (manifest → heading pertama → stem), `year` |
| `rag/corpus/_clean.py` | Gambar/tag HTML dibuang, `<table>` → baris `sel | sel` (toleran tag tak tertutup), entitas HTML, nomor halaman dibuang, baris kosong dirapatkan |
| `rag/corpus/_headings.py` | Pola BAB / Bagian / Paragraf / Pasal. Kata kunci case-insensitive. Judul yang diawali huruf kecil/tanda baca ditolak, jadi `Pasal 15 ayat (1) …` bukan heading |
| `rag/corpus/normalizer.py` | Hierarki konsisten `#` BAB, `##` Bagian, `###` Paragraf, `####` Pasal. Satu bagian `# Pembukaan` untuk teks sebelum BAB/Pasal pertama. Heading non-struktural diturunkan jadi paragraf. Judul yang terpisah baris digabung. Pemulihan Pasal sesuai PRD D6. Dokumen non-peraturan: level heading di-ranking ulang mulai `#`. Deterministik dan idempoten |
| `rag/corpus/dedup.py` | Duplikat persis (SHA-256 teks ternormalisasi) + near-duplicate Jaccard 5-gram ≥ 0,96. Dokumen dengan tahun berbeda tidak pernah duplikat (PRD D7). Kanonik = teks terpanjang |
| `rag/corpus/build.py`, `report.py` | Menulis `artifacts/corpus/documents.jsonl`, `manifest.json` (`corpus_digest`), dan `report.md` (per kategori, tabel BAB/Pasal/inferred/loncatan per peraturan, klaster duplikat) |
| `rag/cli.py`, `rag/config.py` | `python -m rag.cli normalize [--source … --out …]`, `RAGConfig` |
| Test | Unit: loader, metadata, dedup, build, CLI, normalizer (fixture potongan nyata 2018, 2024, statuta + 2 fixture sintetis). Integrasi: `tests/integration/test_normalize_real_docs.py` (dilewati bila `data/` tidak ada) |

## Cara menjalankan

```bash
cd backend
uv run python -m rag.cli normalize      # default: ../data/documents → ../artifacts/corpus
```

## Hasil

- Quality gate: ruff + format lulus, mypy tanpa issue (41 file), pytest **93 passed**.
- 303/303 dokumen diproses, 0 gagal, 62 dokumen peraturan, **40 duplikat dalam 22 klaster**. `corpus_digest` sama pada run ulang (`eb1fedac…`).
- `peraturan-akademik-2024`: Pasal 1–38 berurutan tanpa loncatan. Pasal 17 disisipkan (*inferred*). Pasal 35 dipecah dari heading tempat ia terselip. `# Pasal 7` → `#### Pasal 7 Pemenuhan Beban Belajar`. `## Pasal 2` + `## Penyelenggaraan Program Pendidikan` → `#### Pasal 2 Penyelenggaraan Program Pendidikan`.
- `statuta-pens-2` (94 Pasal), `permendiktisaintek-tentang-statuta-pens` (76) dan `peraturan-akademik-2023` (38): berurutan, tanpa inferensi.
- Seluruh korpus idempoten: `normalize(normalize(x)) == normalize(x)`.

## Keputusan / keterbatasan

- **PRD D6:** Pasal yang di-*inferred* (total 5: 2024 Pasal 17, 2018 Pasal 15, `perak-pens-2022` ×2, `gelar-lulusan-dalam-bahasa-inggris` ×1) hanya diberi heading tanpa judul. Perlu dicek peneliti terhadap PDF asli.
- Loncatan yang tidak bisa diinferensi dilaporkan di `report.md`, tidak ditebak. Ada 13 dokumen, misalnya `peraturan-akademik-2018-2` 34→36 (Pasal 35 memang tidak ada di hasil parsing).
- **PRD D7 (disetujui pengguna):** ambang near-duplicate dinaikkan dari 0,9 ke 0,96, dan dokumen beda tahun tidak pernah duplikat. Dengan ambang lama, `peraturan-akademik-2023` dan SK BAN-PT prodi lain salah ditandai.
- Sisa klaster SK BAN-PT (D3 elin/telkom/elka 2011, D4 elin/elka 2004) teksnya praktis identik (selisih hanya "BAN PT" atau satu salah OCR). Kemungkinan PDF sumbernya sama, jadi hanya kanonik yang diindeks dan metadata judul prodi anggota lain tidak ikut.
- `permendiktisaintek-tentang-statuta-pens` identik dengan `nomor-17-tahun-2025-otk-pens`, jadi terwakili oleh kanoniknya.
- Judul Pasal digabung dari baris berikutnya hanya bila baris itu "mirip judul": ≤ 120 karakter, ≤ 15 kata, diawali huruf kapital, tidak diakhiri tanda baca, bukan butir enumerasi.
