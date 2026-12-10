# TASK-28 · Dokumentasi Akhir

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-10

## Ringkasan

Dokumentasi akhir menyatukan tiga hal: README yang dapat diikuti dari clean clone,
hasil eksperimen yang diekspor ke `docs/results/`, dan tangkapan layar UI untuk buku PA.

| Keluaran | Lokasi |
|---|---|
| README root (setup, arsitektur, reproduksi eksperimen, hasil run final, deployment, quality gate) | `README.md` |
| Hasil eksperimen (tabel, grafik, statistik, contoh kegagalan) | `docs/results/` |
| Indeks + penjelasan artefak hasil | `docs/results/README.md` |
| Tangkapan layar UI (11 layar) | `docs/screenshots/` |
| Indeks + cara mengambil ulang tangkapan layar | `docs/screenshots/README.md` |
| Skrip tangkap layar (dapat dijalankan ulang) | `scripts/screenshots.py` |

## Perubahan pada README

- Langkah reproduksi diperbaiki: `rag.cli chunk --method all` dipisahkan dari
  `rag.cli index --method all` (sebelumnya hanya `index`, padahal chunking adalah
  langkah tersendiri yang menghasilkan `artifacts/chunks/{method}.jsonl`).
- Bagian **Hasil run final** ditambahkan: tabel 3×6 + skor gabungan, alasan tie-break
  memilih `hierarchical`, tautan ke `docs/results/summary.md` dan `docs/progress/TASK-12.md`.
- Bagian **Tangkapan Layar** dengan pratinjau empat layar utama.
- Tabel dokumen penting menambahkan `docs/results/` dan `docs/screenshots/`.

## Hasil eksperimen yang diekspor

`docs/results/` dihasilkan ulang dari run final:

```bash
cd backend
uv run python -m eval.report --run-dir ../artifacts/experiments/test-2026-12-09 --out ../docs/results
```

Isi: `summary.md`/`summary.json`, `stats.md`/`stats.json`, `tables/summary.{md,csv}`,
`tables/per_type.{md,csv}`, `figures/{bar,radar,boxplot}.png`, `failures.md`
(10 item terendah per metode). Angka kunci: `hierarchical` terpilih dengan
faithfulness 0,859 vs baseline 0,69; skor gabungan `recursive` 0,758 tetapi tidak
berbeda signifikan (Wilcoxon-Holm p = 0,654).

## Tangkapan layar

Diambil dari build development dengan korpus penuh terimpor (263 dokumen, 4.823 chunk
metode `hierarchical`) dan run final `test-2026-12-09` diimpor ke halaman evaluasi.
Viewport 1440×900 @2× (gambar 2880×1800). Layar: login, dashboard, dokumen, detail
dokumen, pengguna, log percakapan, evaluasi, chat kosong, streaming, jawaban, sitasi.

`scripts/screenshots.py` di-commit agar hasilnya dapat direproduksi; Playwright
sengaja **tidak** ditambahkan ke dependency proyek (alat dokumentasi, bukan bagian
pipeline/CI) — dicatat di `docs/TECH_STACK.md` § 3.

## Verifikasi

- `python -m py_compile scripts/screenshots.py` → ok; `ruff check`/`ruff format --check`
  dan `mypy` pada skrip → bersih.
- Semua tautan relatif di README menunjuk berkas yang ada (`docs/results/`,
  `docs/screenshots/`, `docs/progress/TASK-12.md`, `docs/progress/TASK-27.md`).
- `docs/results/summary.md` dibangkitkan ulang setelah run selesai sehingga angka
  sesuai `artifacts/experiments/test-2026-12-09/summary.json` (tidak ada sisa angka
  run parsial).
- Quality gate penuh dijalankan pada commit sebelumnya: backend 492 passed,
  4 deselected; frontend `lint`/`typecheck` bersih, `test` 29 passed.

## Keterbatasan

- Screenshot memakai stack development (korpus penuh) dengan run final
  `test-2026-12-09` diimpor ke halaman evaluasi; tampilan identik dengan stack
  produksi karena SPA yang sama. Angka di halaman evaluasi diverifikasi sama
  dengan `docs/results/summary.md` (lihat `docs/progress/TASK-25.md`).
- Skrip butuh Chrome/Chromium sistem (`CHROME_PATH`) dan server dev yang berjalan;
  tidak dijalankan otomatis di CI.
- `docs/results/` menyimpan `summary.md` dengan path run relatif
  (`../artifacts/experiments/test-2026-12-09`); angka dapat diverifikasi ulang dari
  direktori run tersebut.
