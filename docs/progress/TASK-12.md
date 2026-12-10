# TASK-12 · Run Final, Analisis Statistik, Pemilihan Metode

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Run:** `test-2026-12-09`
**Tanggal:** 2026-12-09 (run) – 2026-12-10 (analisis)

## Ringkasan

Run test set final dijalankan untuk ketiga metode chunking pada pipeline identik,
dinilai dengan enam metrik RAGAS, lalu dianalisis dengan Friedman + Wilcoxon-Holm.
**Metode terbaik: `hierarchical`** (faithfulness 0,859 vs baseline 0,69).

| Item | Nilai |
|---|---|
| Run ID | `test-2026-12-09` |
| Test set | `backend/eval/datasets/testset_v1.jsonl` (75 item: 70 answerable, 5 unanswerable) |
| Generator | `gpt-6-luna`, temperature 0, seed 42, prompt `v1` |
| Judge | `gpt-6.2-sol`, 6 metrik RAGAS, embedding `BAAI/bge-m3` (GPU) |
| Retrieval | hybrid dense+BM25, RRF k=60, final_k=5 |
| Chunking | recursive 3.031 chunk · hierarchical 4.823 chunk · semantic 3.804 chunk |
| Kelengkapan | 75/75 respons & 6/6 metrik untuk setiap metode (`gagal_generate=0`, `gagal_judge=0`) |
| Seed | **1 seed** (bukan 3) — lihat Keterbatasan |

## Perintah

```bash
cd backend
uv run python -m eval.run --split test --methods recursive,hierarchical,semantic \
  --concurrency 3 --run-id test-2026-12-09
uv run python -m eval.stats  --run-dir ../artifacts/experiments/test-2026-12-09
uv run python -m eval.report --run-dir ../artifacts/experiments/test-2026-12-09 --out ../docs/results
```

## Hasil (mean ± std, n = 70 item answerable)

| Metode | Ctx Precision | Ctx Recall | Faithfulness | Ans Relevancy | Ans Correctness | Sem Similarity | Gabungan |
|---|---:|---:|---:|---:|---:|---:|---:|
| `recursive` | 0,806 ± 0,303 | 0,811 ± 0,358 | 0,745 ± 0,246 | 0,824 ± 0,175 | 0,580 ± 0,228 | 0,783 ± 0,099 | **0,758** |
| `hierarchical` | 0,750 ± 0,364 | 0,731 ± 0,423 | **0,859 ± 0,198** | 0,732 ± 0,297 | 0,557 ± 0,261 | 0,775 ± 0,101 | 0,734 |
| `semantic` | 0,776 ± 0,341 | 0,731 ± 0,414 | 0,736 ± 0,229 | 0,752 ± 0,281 | 0,548 ± 0,250 | 0,776 ± 0,114 | 0,720 |

Retrieval: hit@5 `recursive` 0,657 · `hierarchical` 0,786 · `semantic` 0,686;
MRR `recursive` 0,546 · `hierarchical` 0,638 · `semantic` 0,587.
Refusal rate item unanswerable: `recursive` 1,0 · `hierarchical` 1,0 · `semantic` 0,8.

## Uji statistik

Friedman per metrik (α = 0,05): signifikan untuk **faithfulness** (χ²=21,16; p<0,001)
dan **answer_relevancy** (χ²=6,34; p=0,042); tidak signifikan untuk context precision
(p=0,459), context recall (p=0,169), answer correctness (p=0,323), semantic similarity
(p=0,905), dan skor gabungan (p=0,202).

Wilcoxon-Holm pada skor gabungan: ketiga pasangan **tidak berbeda signifikan**
(recursive–hierarchical p=0,654; recursive–semantic p=0,153; hierarchical–semantic
p=0,312). Karena skor gabungan `recursive` (0,758) tidak berbeda signifikan dari
peringkat 2 (`hierarchical`, 0,734), aturan § 6 memakai tie-break
**Faithfulness → Answer Correctness → Context Recall**; `hierarchical` menang
(faithfulness 0,859 vs 0,745).

## Keputusan

- `ACTIVE_CHUNKING_METHOD=hierarchical` — nilai ini **sudah** `hierarchical` di `.env`
  dan `.env.example`; tidak ada perubahan konfigurasi yang diperlukan.
- Faithfulness metode terbaik **0,859** vs baseline 0,69 (Rahman et al., 2025),
  Δ **+0,169**; catatan: korpus dan dataset berbeda sehingga hanya indikasi.

## Artefak

| Lokasi | Isi |
|---|---|
| `artifacts/experiments/test-2026-12-09/` | `config.json`, `responses_{method}.jsonl`, `scores_{method}.csv`, `summary.*`, `judge_cache.jsonl`, `run_manifest.json` |
| `docs/results/` | `summary.md`/`summary.json`, `stats.md`/`stats.json`, `tables/summary.{md,csv}`, `tables/per_type.{md,csv}`, `figures/{bar,radar,boxplot}.png`, `failures.md` |

`artifacts/` tetap git-ignored; salinan yang dapat dibaca ada di `docs/results/`.

## Perbaikan infrastruktur selama run

- **Retry transien** (`eval/retry.py`, commit `c0c6c97`): router LLM sempat
  membalas `503 — temporarily overloaded upstream` sehingga satu spike membuang
  satu item. Kini hanya error yang tampak transien (5xx/429/timeout) yang diulang
  dengan backoff eksponensial (4 percobaan, 15–120 s); model, prompt, temperature,
  dan seed tidak berubah. `judge_cache.jsonl` tetap tidak menyimpan metrik gagal,
  jadi run ulang hanya menghitung yang belum ada.
- **NUL byte** (`app/services/ingestion.py`, commit `9a0c70a`): satu berkas korpus
  hasil konversi PDF (`rencana-strategis-pens-2020-2024.md`) memuat 1.160 byte 0x00
  yang ditolak PostgreSQL. Impor aplikasi kini membuang NUL sebelum insert;
  artefak eksperimen tidak diubah (masih memuat NUL seperti aslinya).

## Keterbatasan

- **Satu seed, bukan tiga.** § 5 butir 4 menyarankan 3 seed "bila anggaran
  memungkinkan"; setiap item judge butuh ±2 menit (6 metrik serial) dan total run
  ±8 jam dengan 503 intermiten, sehingga hanya 1 seed dijalankan. Std yang
  dilaporkan adalah sebaran **antar pertanyaan**, bukan antar seed; perbedaan
  antar metode yang tipis (mis. context precision) belum stabil terhadap seed.
- Urutan run `recursive → hierarchical → semantic`; run sempat terhenti oleh
  OOM karena proses aplikasi berjalan paralel di mesin yang sama (RAM 11 GB).
  Setelah proses aplikasi dihentikan, run dilanjutkan dengan `--run-id` sama
  (respons & cache dipakai ulang) sampai `gagal_*=0`.
- Semua metode berbagi generator yang sama; perbedaan faithfulness karena
  konteks yang diberikan, bukan model.
- Rata-rata answer correctness relatif rendah (0,55–0,58) untuk ketiga metode;
  penyebab utama adalah jawaban model yang menolak ("tidak ditemukan") pada
  pertanyaan yang sebenarnya terjawab (lihat `docs/results/failures.md`).
