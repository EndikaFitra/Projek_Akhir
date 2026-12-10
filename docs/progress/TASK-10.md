# TASK-10 · Runner Eksperimen & Metrik RAGAS

**Status:** selesai — run dev 3 metode × 18 item berhasil, 0 error judge · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03 (run 2026-12-09)

## Ringkasan

Runner eksperimen dibuat sesuai [EVALUATION.md](../EVALUATION.md) § 5. Satu perintah menghasilkan respons, enam metrik RAGAS, metrik retrieval non-LLM, ringkasan, dan manifest untuk setiap metode chunking dengan konfigurasi terkontrol yang sama.

| Berkas | Isi |
|---|---|
| `backend/eval/run.py` | CLI: validasi konfigurasi, generate respons, panggil judge, tulis `summary.{csv,md,json}` dan `run_manifest.json` |
| `backend/eval/runner.py` | Inti: resume generasi, penilaian per item, agregasi per tipe, penulisan CSV/Markdown, `wide_summary()` untuk UI admin |
| `backend/eval/judge.py` | `RagasScorer` (6 metrik koleksi RAGAS 0.4.4), wrapper `bge-m3` → `BaseRagasEmbedding`, factory judge instructor |
| `backend/eval/cache.py` | Cache judge JSONL per (metrik, model, pertanyaan, jawaban, konteks, referensi) |
| `backend/eval/testset.py` | Loader test set tervalidasi, filter split, digest, pembacaan manifest korpus/chunk |
| `backend/eval/metrics.py` | token-F1, Hit@5, MRR, deteksi penolakan, mean/std/p95 |
| `backend/tests/unit/test_eval_runner.py` | 11 test: resume, cache, retry kegagalan judge, refusal, metrik retrieval, agregasi, bentuk `summary.json` |

## Perintah

```bash
cd backend
# Run dev lengkap
uv run python -m eval.run --split dev --methods recursive,hierarchical,semantic --run-id dev-2026-12-06

# Smoke tanpa biaya judge
uv run python -m eval.run --split dev --methods hierarchical --limit 3 --no-judge
```

Output di `artifacts/experiments/{run_id}/`:

- `config.json` — variabel terkontrol + digest; run ulang wajib identik.
- `responses_{method}.jsonl` — jawaban + konteks + latensi + token.
- `scores_{method}.csv` — skor per pertanyaan.
- `summary_{method}.json` — agregat 6 metrik, per tipe, refusal, latensi.
- `summary.csv` (long-form), `summary.md`, `summary.json` (bentuk wide `{metode: {metrik: mean}}`).
- `run_manifest.json` — status, git commit, versi paket, konfigurasi, `timestamp`/`finished_at`.

## Desain

- **Keadilan antar-metode:** embedding, model generator, prompt `v1`, parameter retrieval, mode `hybrid`, dan test set divalidasi lewat digest/hash. Query rewriting dimatikan.
- **Resume:** respons sukses tidak dibuat ulang; baris error dicoba ulang. Cache judge menyimpan nilai per metrik, sehingga run yang terputus tidak memanggil ulang LLM untuk item yang sudah dinilai.
- **Item `unanswerable`:** tidak dinilai dengan metrik konteks; dihitung `refusal_rate` dari kecocokan teks penolakan kanonik.
- **Metrik retrieval:** Hit@5 dan MRR dari token-F1 ≥ 0,5 antara chunk ter-retrieve dan `reference_contexts` (sesuai § 4).
- **Judge:** `EVAL_LLM_MODEL=gpt-6.2-sol`, terpisah dari generator `gpt-6-luna`; embedding judge memakai `bge-m3` yang sama.

## Hasil run dev (`dev-2026-12-06`, 18 item: 17 answerable + 1 unanswerable)

| Metode | CtxPrec | CtxRec | Faith | AnsRel | AnsCorr | SemSim | Hit@5 | MRR | Refusal |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `recursive` | 0.743 | 0.853 | 0.773 | 0.887 | 0.617 | 0.761 | 0.824 | 0.577 | 1.000 |
| `hierarchical` | 0.643 | 0.784 | **0.967** | 0.804 | 0.588 | 0.770 | 0.824 | **0.627** | 1.000 |
| `semantic` | **0.762** | 0.804 | 0.663 | 0.790 | 0.560 | 0.754 | 0.765 | 0.580 | 1.000 |

- Status manifest: `completed`; 3 × 18 respons, 3 × 18 skor, `gagal_judge=0`, `gagal_generate=0`.
- Waktu dinding total ± 21 menit (18 × 3 item generation + 6 metrik × 17 item judging, `--concurrency 3`).
- `refusal_rate=1.000` untuk semua metode: satu-satunya item `unanswerable` di dev dijawab dengan penolakan kanonik.

### Kegagalan yang ditemukan dan ditangani

1. **`hierarchical.pkl` hilang** — efek skenario E2E TASK-26 (lihat [TASK-26](TASK-26.md)). Dibangun ulang: 4823 chunk = 4823 Chroma = 4823 BM25, `hapus=0`.
2. **Judge timeout pada Q072 (`recursive`)** — `answer_correctness` gagal 60 s (`LLM_TIMEOUT_SECONDS=60`) pada jawaban 2.345 karakter, sehingga 1 metrik kosong. Run ulang dengan `LLM_TIMEOUT_SECONDS=240` mengisi metrik itu tanpa memanggil ulang yang sudah ter-cache; hasil akhir `gagal_judge=0`.
3. **`summary.json` tidak terbaca UI admin** — runner hanya menulis CSV long-form, sementara `app.services.evaluations.load_summary` mengharapkan `{metode: {metrik: angka}}`. Ditambahkan `wide_summary()` + `summary.json` dan field `timestamp`/`finished_at` di manifest (commit `2fad33e`).

## Verifikasi

- `ruff check`, `ruff format --check`, `mypy eval` bersih.
- `pytest tests/unit/test_eval_runner.py`: **11 passed**; `pytest -q` keseluruhan: **484 passed, 4 deselected**.
- Resume idempoten: menjalankan ulang perintah yang sama tidak menambah respons maupun panggilan judge untuk item yang sudah selesai (diverifikasi saat mengisi Q072 — dari 314 menjadi 320 baris cache, hanya 1 item × 6 metrik).
- `summary.json` hasil run diuji round-trip lewat `parse_summary_json` milik aplikasi: identik.

## Keterbatasan

- Run dev hanya 18 item (± 19% test set); jangan memakai angka di atas sebagai hasil eksperimen. Run final ada di TASK-12.
- `--no-judge` hanya untuk smoke; ringkasan tanpa metrik RAGAS tidak boleh dilaporkan sebagai hasil eksperimen.
- Judge memanggil router LLM eksternal; latensi per item sangat bervariasi (25–146 s) dan bisa timeout. Timeout default 60 s terlalu ketat untuk jawaban panjang — gunakan `LLM_TIMEOUT_SECONDS=240` untuk run penuh.
- Model judge harus mendukung structured output (instructor + `response_format` JSON); router yang menolak JSON mode akan mencatat `metric_errors` per item.
