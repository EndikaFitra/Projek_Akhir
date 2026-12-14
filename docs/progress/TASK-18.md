# TASK-18 · Admin monitoring & evaluasi API

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `app/api/v1/admin_monitoring.py` | `GET /admin/stats`, `GET /admin/conversations`, `GET /admin/conversations/{message_id}`, `GET/PATCH /admin/settings` |
| `app/api/v1/admin_evaluations.py` | `GET /admin/evaluations`, `GET /admin/evaluations/{id}`, `POST /admin/evaluations/import`, `POST /admin/evaluations/online` (202) |
| `app/services/monitoring.py` | Perhitungan counter, log percakapan, penggabungan pertanyaan/jawaban/konteks per turn |
| `app/services/evaluations.py` | Parsing `summary.json`/`summary.csv`, upsert run offline + hasil per metode, pembuatan run online, eksekusi evaluasi + agregasi |
| `app/services/online_eval.py` | Evaluator default RAGAS (Faithfulness + Answer Relevancy, `EVAL_LLM_MODEL`), import RAGAS ditunda sampai job berjalan |
| `app/workers/evaluations.py` | Runner background evaluasi online (sesi DB sendiri) |
| `app/repositories/monitoring.py` | Query statistik (`count`, `avg`, `date_trunc`), filter log (email/tanggal/rating), tetangga pesan, `message_contexts` |
| `app/repositories/evaluations.py` | CRUD run/result, sampel jawaban terbaru, pertanyaan sebelum jawaban |
| `app/core/runtime.py` | Override metode chunking aktif secara in-memory + reset untuk test |
| `app/schemas/monitoring.py`, `app/schemas/evaluations.py` | Bentuk respons/permintaan |

### Semantik yang dipakai

- `documents`/`chunks`: hanya dokumen `is_active`.
- `questions_today`: pesan `role=user` sejak 00:00 UTC.
- `avg_latency_ms`: rata-rata `latency_ms.total` seluruh jawaban asisten yang mencatatnya.
- `positive_feedback_ratio`: 👍/(👍+👎), `null` bila belum ada feedback.
- `questions_per_day`: 7 hari UTC terakhir, hari kosong diisi 0.
- Filter percakapan: `user` (substring email), `date_from`/`date_to` (tanggal UTC, inklusif), `rating` (`1`/`-1`, nilai `0` → 422).
- Import: `summary.json` (`{metode: {metrik: skor}}`, boleh dibungkus `methods`) diprioritaskan; jika tidak ada, `summary.csv` dengan kolom `method`. Nilai seperti `"0,81 ± 0,02"` diambil angka pertamanya. `run_manifest.json` disimpan di `config`. Re-import memperbarui run dan mengganti seluruh `evaluation_results`.
- Evaluasi online: sampel `sample_size` jawaban asisten selesai terbaru; untuk setiap jawaban diambil pertanyaan sebelumnya dan snapshot konteks; hasil per pesan disimpan dengan `method` = metode chunking pesan (fallback metode run), lalu `summary` = rata-rata per metode. Kegagalan → `status=failed`, `summary={"error": "..."}`.
- `/admin/settings`: override metode aktif disimpan di memori proses (bukan `.env`), dipakai `active_method()` sehingga percakapan berikutnya memakai metode baru.

## Hasil verifikasi

`tests/integration/test_admin_monitoring.py` (11 test) + `tests/unit/test_evaluation_summary.py` (10 test) + 1 test runtime override di `tests/unit/test_rag_provider.py`.

- **Stats akurat:** 2 dokumen (1 aktif 2 chunk, 1 nonaktif 3 chunk) → `documents=1`, `chunks=2`; 3 akun; 2 pertanyaan hari ini; `avg_latency_ms=30`; rasio feedback `0.5`; deret 7 hari berakhir hari ini dengan hitungan 2.
- **Stats kosong:** semua counter 0/null, deret 7 hari nol.
- **Log percakapan:** total 4 pesan; urutan terbaru dulu; filter `user`, `rating=1`/`-1`, `date_to` hari ini, `date_from` besok (0), dan paginasi `page=2&size=2`.
- **Detail:** untuk pesan asisten → pertanyaan dari pesan user sebelumnya, jawaban, rating, dan konteks (rank, skor RRF); untuk pesan user → jawaban asisten berikutnya; id tak dikenal → 404.
- **Settings:** default `hierarchical`, PATCH `semantic` tercermin pada GET berikutnya, nilai ilegal → 422.
- **Import:** run baru 201 dengan `run_type=offline`, `status=completed`, `methods`, `summary`, `config` dari manifest, `started_at` dari manifest, 2 baris hasil; re-import mengganti hasil tanpa duplikasi (tetap 2 baris) dan memperbarui summary; folder tidak ada → 404; `run_key` dengan `/` → 422.
- **Online sukses:** evaluator palsu dipanggil dengan pertanyaan/jawaban/konteks yang benar; run `completed`, satu baris `evaluation_results` berisi `message_id` dan metrik, summary rata-rata per metode.
- **Online gagal:** evaluator melempar error → run `failed`, `summary.error` = `RuntimeError: judge tidak tersedia`, hasil kosong.
- **Validasi:** `sample_size` 0 dan 500 → 422; run tak dikenal → 404.
- **RBAC:** user biasa 403 untuk stats/conversations/evaluations/settings, tanpa token 401.
- **Unit:** parsing skor (`"0,81 ± 0,02"`, `n/a`, bool), `summary.json` (termasuk wrapper `methods`), `summary.csv`, file hilang/JSON rusak, agregasi mean per metode, override runtime.
- Quality gate: ruff + format lulus, mypy bersih (107 file), pytest **432 passed** (4 `slow` di-deselect).

## Cara menjalankan

```bash
cd backend
# impor hasil eksperimen (setelah `python -m eval.run`)
curl -X POST localhost:8000/api/v1/admin/evaluations/import \
  -H "Authorization: Bearer <admin>" -H 'Content-Type: application/json' \
  -d '{"run_key":"2026-12-01T10-00-00"}'

# evaluasi online 20 jawaban terakhir
curl -X POST localhost:8000/api/v1/admin/evaluations/online \
  -H "Authorization: Bearer <admin>" -H 'Content-Type: application/json' \
  -d '{"sample_size":20}'

# ganti metode aktif (runtime)
curl -X PATCH localhost:8000/api/v1/admin/settings \
  -H "Authorization: Bearer <admin>" -H 'Content-Type: application/json' \
  -d '{"active_chunking_method":"semantic"}'
```

## Keterbatasan

- `ragas` 0.4.3 yang terpasang gagal diimpor (`langchain_community.chat_models.vertexai` tidak ada). Evaluator default karena itu menandai run online `failed` dengan pesan jelas sampai dependensi diperbaiki (TASK-10/19). Jalur penulisan `evaluation_results` sudah diuji dengan evaluator pengganti.
- Metode aktif bersifat per proses dan hilang saat restart; belum ada tabel pengaturan.
- Import summary mengasumsikan bentuk JSON/CSV di atas; runner eksperimen (TASK-10) harus menulis `summary.json`/`summary.csv` dengan konvensi ini.
- Statistik menghitung seluruh metode chunking pada `chunks` (bukan hanya metode aktif) agar ukuran knowledge base terlihat.
- Detail percakapan mengandalkan urutan `created_at`; pesan dengan timestamp identik dapat terurut tidak stabil (kini `create_message` menetapkan timestamp eksplisit per pesan).
- Evaluasi online menyimpan snapshot konteks yang ada; jawaban tanpa konteks tetap dievaluasi dengan konteks kosong.
