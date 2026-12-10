# Korpus Data

## 1. Lokasi & Sumber

| Path | Isi | Status |
|---|---|---|
| `data/documents/*.md` | **303 dokumen markdown** hasil parsing PDF dari <https://www.pens.ac.id/dokumen/> | **Sumber utama, read-only** |
| `data/manifest.json` | 1.186 entri: `file_id`, `category_id`, `title`, `ext`, `size`, `download_url`, `relative_path` | Metadata sumber; cocokkan via nama file (stem) |
| `data/documents_by_type/` | PDF asli dikelompokkan ke 16 kategori (`01_Undang-Undang…` s.d. `16_Lain-lain`) | Pakai nama folder sebagai `category` |
| `data/documents_extracted/` | Output parser lama (markdown + images + json) | Referensi saja |
| `data/canonical/`, `data/chunks/`, `data/app.db`, `data/api/`, `data/corpus_*` | Artefak percobaan sebelumnya | Referensi saja, jangan dijadikan dependensi |

## 2. Karakteristik (hasil observasi)

- Ukuran file: min ± 0,5 KB, median ± 5 KB, maks ± 249 KB (`5-tata-cara-penanganan-pelanggaran-etik-5-fix.md`).
- Hanya **± 62 dokumen** memiliki heading `Pasal`; sisanya SK, sertifikat akreditasi, formulir, kalender, laporan, dll.
- Dokumen inti peraturan akademik: `peraturan-akademik-2018-2.md`, `peraturan-akademik-2023.md`, `peraturan-akademik-2024.md`, `statuta-pens-2.md`, `permendiktisaintek-tentang-statuta-pens.md`, `peraturan-direktur_tentang-*.md`, `1..5-kode-etik-*.md`, `uu-12-tahun-2012_*.md`, pedoman/panduan.
- **Level heading tidak konsisten** — contoh nyata:
  - `# BAB I KETENTUAN UMUM` vs `## BAB I KETENTUAN UMUM`; ada pula `# Pasal 7 …` (level 1).
  - Judul terpisah dari nomor: `## BAB II` lalu `## PROGRAM PENDIDIKAN`; `## Pasal 2` lalu `## Penyelenggaraan Program Pendidikan`.
  - Kalimat isi kadang ikut menjadi heading: `## Dalam peraturan ini yang dimaksud dengan:`.
  - Pembukaan (Menimbang/Mengingat/MEMUTUSKAN/Menetapkan) juga berupa heading.
- **Ayat** ditulis sebagai baris teks `(1) …`, `(2) …`; huruf sebagai `a. …`.
- **Tabel HTML** (`<table>…</table>`) ada di ± 107 file — termasuk tabel yang membungkus seluruh isi formulir.
- **Referensi gambar** (`<img src="images/…">` / `![](images/…)`) ada di ± 213 file, tetapi berkas gambar **tidak ada** di folder ini.
- Ada **duplikat/near-duplikat** (mis. `1996-sk-…-listrik.md`, `-2.md`, `-3.md`; `cetak_draft_…perdir_pengelolaan-sdm.md` ≈ `peraturan-direktur-nomor-4-tahun-2018-…`).
- Beberapa peraturan memiliki **versi berbeda** (peraturan akademik 2018/2023/2024) — jawaban harus menyebut versi/tahun dokumen.

## 3. Normalisasi (TASK-02) → `artifacts/corpus/documents.jsonl`

Normalisasi menghasilkan teks bersih + **heading hierarki yang konsisten**, dipakai sebagai input identik untuk ketiga metode chunking.

1. **Bersihkan**: hapus tag `<img>`/`![](…)`, `<br>`, whitespace berlebih, nomor halaman yang berdiri sendiri.
2. **Tabel HTML → Markdown/plain text** (baris per baris, sel dipisah ` | `). Pertahankan isi, buang markup.
3. **Rekonstruksi hierarki** (deterministik, berbasis aturan pada heading yang sudah ada — bukan regex atas teks bebas):
   - `BAB <romawi>` → level `#`; `Bagian <ke-…>` → `##`; `Paragraf <n>` → `###`; `Pasal <n>` → `####`.
   - Heading berikutnya yang bukan pola struktural dan langsung mengikuti `BAB`/`Pasal` tanpa isi → gabungkan sebagai judul (`#### Pasal 2 Penyelenggaraan Program Pendidikan`).
   - Heading non-struktural lain (mis. `Dalam peraturan ini…`) → turunkan menjadi paragraf biasa.
   - Pembukaan (Menimbang … Menetapkan) → satu section `Pembukaan`.
   - Dokumen tanpa pola Pasal → pertahankan heading asli dengan level dinormalisasi (h1→`#`, h2→`##`).
4. **Metadata dokumen**: `doc_id` (slug nama file), `title` (heading pertama / manifest), `category` (dari `documents_by_type`), `year` (regex tahun pada nama file/judul), `source_url` (manifest), `sha256`, `is_regulation` (punya ≥ 1 Pasal), `duplicate_of` (jika hash teks ternormalisasi sama, atau Jaccard 5-gram ≥ 0,96; dua dokumen yang tahunnya sama-sama diketahui dan berbeda **tidak pernah** dianggap duplikat — lihat PRD D7).
5. **Laporan QA**: jumlah dokumen per kategori, jumlah BAB/Pasal terdeteksi, dokumen yang gagal direkonstruksi, daftar duplikat → `artifacts/corpus/report.md`.

Skema satu baris JSONL:

```json
{
  "doc_id": "peraturan-akademik-2024",
  "title": "Peraturan Direktur PENS Nomor 2 Tahun 2024 tentang Peraturan Akademik",
  "category": "04_Peraturan Direktur & Peraturan Internal",
  "year": 2024,
  "source_file": "data/documents/peraturan-akademik-2024.md",
  "source_url": "https://www.pens.ac.id/download/...",
  "sha256": "…",
  "is_regulation": true,
  "duplicate_of": null,
  "markdown": "# BAB I KETENTUAN UMUM\n#### Pasal 1 Pengertian Umum\n..."
}
```

## 4. Aturan Pemakaian

- **Indeks retrieval**: semua dokumen non-duplikat (keputusan D3 di PRD).
- **Dataset uji**: diambil terutama dari dokumen `is_regulation=true` dan pedoman akademik (lihat [EVALUATION.md](EVALUATION.md)).
- Ketiga metode chunking **wajib** membaca `documents.jsonl` yang sama (cek `corpus_digest` di manifest build).
