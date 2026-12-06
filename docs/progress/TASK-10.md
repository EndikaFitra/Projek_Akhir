# TASK-10 · Runner Eksperimen & Metrik RAGAS

**Status:** implementasi selesai, **run dev 3 metode belum dijalankan** (menunggu test set tervalidasi + indeks Chroma) · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

Runner eksperimen dibuat sesuai [EVALUATION.md](../EVALUATION.md) § 5. Satu perintah menghasilkan respons, enam metrik RAGAS, metrik retrieval non-LLM, ringkasan, dan manifest untuk setiap metode chunking dengan konfigurasi terkontrol yang sama.

| Berkas | Isi |
|---|---|
| `backend/eval/run.py` | CLI: validasi konfigurasi, generate respons, panggil judge, tulis `summary.csv/md` dan `run_manifest.json` |
| `backend/eval/runner.py` | Inti: resume generasi, penilaian per item, agregasi per tipe, penulisan CSV/Markdown |
| `backend/eval/judge.py` | `RagasScorer` (6 metrik koleksi RAGAS 0.4.4), wrapper `bge-m3` → `BaseRagasEmbedding`, factory judge instructor |
| `backend/eval/cache.py` | Cache judge JSONL per (metrik, model, pertanyaan, jawaban, konteks, referensi) |
| `backend/eval/testset.py` | Loader test set tervalidasi, filter split, digest, pembacaan manifest korpus/chunk |
| `backend/eval/metrics.py` | token-F1, Hit@5, MRR, deteksi penolakan, mean/std/p95 |
| `backend/tests/unit/test_eval_runner.py` | 10 test: resume, cache, retry kegagalan judge, refusal, metrik retrieval, agregasi, loader test set |

## Perintah

```bash
cd backend
# Run dev lengkap (setelah test set & indeks siap)
uv run python -m eval.run --split dev --methods recursive,hierarchical,semantic

# Smoke tanpa biaya judge
uv run python -m eval.run --split dev --methods hierarchical --limit 3 --no-judge
```

Output di `artifacts/experiments/{run_id}/`:

- `config.json` — variabel terkontrol + digest; run ulang wajib identik.
- `responses_{method}.jsonl` — jawaban + konteks + latensi + token.
- `scores_{method}.csv` — skor per pertanyaan.
- `summary_{method}.json` — agregat 6 metrik, per tipe, refusal, latensi.
- `summary.csv`, `summary.md`, `run_manifest.json`.

## Desain

- **Keadilan antar-metode:** embedding, model generator, prompt `v1`, parameter retrieval, mode `hybrid`, dan test set divalidasi lewat digest/hash. Query rewriting dimatikan.
- **Resume:** respons sukses tidak dibuat ulang; baris error dicoba ulang. Cache judge menyimpan nilai per metrik, sehingga run yang terputus tidak memanggil ulang LLM untuk item yang sudah dinilai.
- **Item `unanswerable`:** tidak dinilai dengan metrik konteks; dihitung `refusal_rate` dari kecocokan teks penolakan kanonik.
- **Metrik retrieval:** Hit@5 dan MRR dari token-F1 ≥ 0,5 antara chunk ter-retrieve dan `reference_contexts` (sesuai § 4).
- **Judge:** `EVAL_LLM_MODEL=gpt-6.2-sol` (diperbarui di `.env`), terpisah dari generator `gpt-6-luna`; embedding judge memakai `bge-m3` yang sama.

## Verifikasi

- `ruff check`, `ruff format --check`, `mypy eval` bersih.
- `pytest tests/unit/test_eval_runner.py`: **10 passed**.
- Uji jalur nyata satu item: pipeline menghasilkan jawaban, lalu `RagasScorer` mengembalikan 6 skor tanpa error (`context_precision=1.0`, `context_recall=1.0`, `faithfulness=0.33`, `answer_relevancy=0.74`, `answer_correctness=0.80`, `semantic_similarity=0.81`).

## Keterbatasan / belum selesai

- **AC run dev 3 metode masih menunggu dataset final.** `backend/eval/datasets/testset_v1.jsonl` belum ada karena review TASK-09 belum selesai. Prasyarat lain sudah siap: ketiga indeks terisi (3031/4823/3804) dan runner sudah diuji end-to-end (lihat § Verifikasi di bawah).
- `--no-judge` hanya untuk smoke; ringkasan tanpa metrik RAGAS tidak boleh dilaporkan sebagai hasil eksperimen.
- Statistik Friedman/Wilcoxon dan grafik baru dibuat di TASK-12.
- Model judge harus mendukung structured output (instructor + `response_format` JSON); router yang menolak JSON mode akan mencatat `metric_errors` per item.

## Verifikasi end-to-end (2026-12-05)

Prasyarat yang sebelumnya menahan task ini kini terpenuhi: ketiga koleksi Chroma terisi, BM25 pkl ada, dan router LLM menjawab.

Test set sementara dibuat dari `artifacts/eval/draft/review.csv` dengan semua baris ditandai `validated=true`, ditulis ke `/tmp` (bukan ke repo), hanya untuk menguji runner. Hasilnya **tidak boleh** dilaporkan sebagai hasil eksperimen.

### 1. `--no-judge` (3 metode × 3 item dev)

```
[recursive]    respons=3 skor=3 gagal_generate=0 gagal_judge=0
[hierarchical] respons=3 skor=3 gagal_generate=0 gagal_judge=0
[semantic]     respons=3 skor=3 gagal_generate=0 gagal_judge=0
Status: completed
```

Hit@5 / MRR keluar (mis. `hierarchical` Hit@5 1.000, MRR 0.528), kolom RAGAS kosong sesuai rancangan. Semua artefak terbentuk: `config.json`, `responses_*.jsonl`, `scores_*.csv`, `summary*.{json,csv,md}`, `run_manifest.json`.

### 2. Run ber-judge (`hierarchical`, 2 item)

| context_precision | context_recall | faithfulness | answer_relevancy | answer_correctness | semantic_similarity |
|---:|---:|---:|---:|---:|---:|
| 0.902 | 1.000 | 0.800 | 0.799 | 0.454 | 0.617 |

`gagal_judge=0` — keenam metrik terisi lewat `gpt-6.2-sol`.

### 3. Resume idempoten

Menjalankan ulang perintah yang sama selesai dalam 11 s (vs beberapa menit), `responses_hierarchical.jsonl` **identik byte-per-byte** (`diff -q` → sama). LLM generasi dan judge tidak dipanggil ulang.

### Perbaikan yang ditemukan saat verifikasi

Run pertama gagal total: `CUDA out of memory` pada **setiap** item ketiga metode. Penyebabnya `--concurrency 3` menjalankan tiga metode paralel, dan tiap forward pass mengalokasikan buffer aktivasi sendiri di GPU 6 GB. `Embedder._encode` sekarang dilindungi `threading.Lock` (satu encode sekaligus) — lihat commit `fix(rag): serialize embedder encode calls`. Setelah itu ketiga metode selesai tanpa error.

### Quality gate

`ruff` + `format` + `mypy` bersih; `pytest` **472 passed, 4 deselected**.
