# TASK-17 · Chat API + SSE

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `app/api/v1/chat.py` | `GET/POST /chat/sessions`, `GET/PATCH/DELETE /chat/sessions/{id}`, `POST /chat/sessions/{id}/messages` (SSE, 20/menit/user), `POST /chat/messages/{id}/feedback` |
| `app/services/chat.py` | Sesi (pemilik dicek, sesi user lain → 404), penyimpanan pesan sebelum stream, penulisan jawaban akhir lewat sesi DB baru, event SSE, feedback upsert |
| `app/services/rag_pipeline.py` | `PipelineProvider`: merakit `HybridRetriever` (chunk aktif dari PostgreSQL + Chroma metode aktif + BM25) dan `ChatOpenAI` sesuai konfigurasi `.env`; cache per proses dengan fingerprint `(method, n_chunks, max(chunks.updated_at), max(documents.updated_at))` |
| `app/repositories/chat.py` | Query sesi/pesan/konteks/feedback (tanpa commit) |
| `app/schemas/chat.py` | `SessionOut/Create/Update`, `SessionDetail` (+`MessageDetail.feedback`), `MessageCreate`, `FeedbackRequest/Out` |
| `app/api/deps.py` | Dependensi `SessionFactory` dan `PipelineProviderDep` (mudah di-override saat test) |
| `app/core/ratelimit.py` | `bearer_key`: kunci rate limit = hash token Bearer, fallback alamat klien |
| `rag/pipeline.py` | Event `start` kini menyertakan `contexts` (log retrieval) agar API dapat menyimpan `message_contexts` tanpa retrieval ganda |

Alur `POST /chat/sessions/{id}/messages`:

1. Sesi dimuat dan kepemilikan diverifikasi (404 bila bukan milik pemanggil).
2. `prepare_turn`: judul otomatis (60 char) bila masih kosong, pesan user + placeholder asisten (`status=streaming`) disimpan, `updated_at` sesi dinaikkan.
3. Pipeline diambil dari cache; bila `KNOWLEDGE_BASE_EMPTY`/`LLM_UNAVAILABLE`, stream tetap dibuka dan mengirim event `error`.
4. `stream_turn`: `start` → `token`* → `citations` → `done`; jawaban akhir, sitasi, `rewritten_query`, `latency_ms`, `usage` dan `message_contexts` ditulis lewat sesi baru; kegagalan → event `error` + pesan `status=error`.

## Hasil verifikasi

`tests/integration/test_chat.py` (12 test) memakai pipeline palsu dan session factory yang memakai koneksi PostgreSQL test (rollback per test). `tests/unit/test_rag_provider.py` (4 test) menguji pemetaan konfigurasi, pemilihan metode aktif dan cache BM25.

- **Sesi:** create 201 → list (paginasi) → rename → detail berisi pesan user+asisten; delete 204 lalu GET 404 dan sesi hilang dari daftar; judul otomatis dari pertanyaan pertama.
- **Isolasi:** user lain mendapat 404 untuk GET/POST/PATCH/DELETE sesi milik orang lain; judul asli tidak berubah.
- **SSE sukses:** urutan `start, token, token, citations, done`; delta digabung sama dengan jawaban; sitasi memuat `pasal`/`chunk_id`; `latency_ms.total` diteruskan; pesan asisten `status=complete` dengan `model`, `rewritten_query`, `citations`, `latency_ms`; `message_contexts` tersimpan (rank, dense/bm25 rank).
- **Multi-turn:** pesan kedua mengirim `history` dua pesan terakhir dan `rewrite=True`.
- **Kegagalan pipeline:** event `error` `LLM_ERROR` dengan pesan asli; pesan asisten `status=error`, `usage.error` terisi, tidak ada konteks tersimpan.
- **Knowledge base kosong:** `provider.get` melempar 503 `KNOWLEDGE_BASE_EMPTY` → event `error` dengan kode tersebut; pesan user tetap tersimpan.
- **Feedback:** rating 1 lalu -1 (upsert, satu baris per pesan), tampil di detail sesi; menilai pesan user → 400 `INVALID_FEEDBACK_TARGET`; pesan user lain/tidak dikenal → 404; rating 0 → 422.
- **Rate limit:** 20 permintaan pertama 200, permintaan ke-21 → 429 `RATE_LIMITED`.
- **Auth:** tanpa token → 401; konten kosong/judul kosong → 422.
- **Wiring RAG:** `rag_config` memetakan env (`EMBEDDING_MODEL`, `LLM_MODEL`, `RETRIEVAL_FINAL_K`, `RRF_K`, `LLM_API_KEY`); `active_method` mengikuti `ACTIVE_CHUNKING_METHOD`; BM25 dibangun sekali lalu dimuat dari disk; file BM25 rusak dibangun ulang.
- Quality gate: ruff + format lulus, mypy bersih (96 file), pytest **404 passed** (4 `slow` di-deselect).

## Cara menjalankan

```bash
cd backend
uv run fastapi dev app/main.py
# butuh LLM_API_KEY dan index Chroma/BM25 yang sudah dibangun:
uv run python -m rag.cli index --method all
```

Contoh streaming:

```bash
curl -N -X POST localhost:8000/api/v1/chat/sessions/<id>/messages \
  -H "Authorization: Bearer <token>" -H 'Content-Type: application/json' \
  -d '{"content":"Berapa lama cuti akademik?"}'
```

## Keterbatasan

- Pesan pertama memicu muat model bge-m3 (~20 detik di CPU) dan pembacaan seluruh chunk metode aktif; pesan berikutnya memakai cache selama fingerprint tidak berubah.
- Bila klien memutus koneksi di tengah stream, pesan asisten tetap `status=streaming` (belum ada pembersihan saat disconnect).
- Cache pipeline bersifat per proses; dengan beberapa worker Uvicorn setiap worker memuat pipeline sendiri.
- Rate limit disimpan in-memory per proses dan per token; restart proses mengosongkan hitungan.
- Feedback hanya rating/komentar; belum ada endpoint daftar feedback untuk monitoring (TASK-18).
- Streaming belum mengirim heartbeat; proxy dengan idle timeout sangat pendek dapat memutus koneksi.
