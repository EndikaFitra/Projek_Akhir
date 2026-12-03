# TASK-16 · Manajemen dokumen & ingestion job

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `app/services/ingestion.py` | Pipeline `parse → normalize → chunk → embed → Chroma → chunks (DB) → BM25 → ready` dengan progres per stage; `upload_document`, `replace_file`, `queue_reindex`, `update_document`, `delete_document`, `rebuild_bm25`, `validate_upload`, `slugify` |
| `app/workers/ingestion.py` | `run_job_in_background(job_id)` — membuka sesi sendiri lalu menjalankan job (dipanggil `BackgroundTasks` setelah respons 202) |
| `app/repositories/documents.py` | Query `documents`/`ingestion_jobs`/`chunks`: filter+paginasi, job terakhir/aktif, `chunks_for_method` (aktif saja), `methods_for_document`, `replace_chunks`, `delete_chunks_for_document` |
| `app/api/v1/admin_documents.py` | Router `/admin/*` dengan `require_role(ADMIN)`: `GET/POST /documents`, `GET/PATCH/DELETE /documents/{id}`, `PUT /documents/{id}/file`, `POST /documents/{id}/reindex`, `GET /documents/{id}/chunks`, `GET /jobs/{job_id}` |
| `app/schemas/documents.py` | `DocumentOut`, `DocumentDetail` (+`last_job`), `DocumentAccepted` (`{document, job_id}`), `DocumentUpdate`, `ReindexRequest`, `ChunkOut`, `IngestionJobOut` |
| `rag/stores/chroma_store.py` | Tambahan `ids_for_document` dan `set_document_active` (flip metadata `is_active` tanpa re-embed) |
| `app/scripts/import_corpus.py` | `python -m app.scripts.import_corpus --method <m\|all> [--limit N] [--force]`: impor massal korpus (FR-DOC-7) lewat `run_job` yang sama, BM25 dibangun sekali di akhir, idempoten per `(doc_key, sha256, method)` |
| Konfigurasi | `UPLOAD_DIR` (default `artifacts/uploads/`), `MAX_UPLOAD_BYTES` (50 MB) — keputusan PRD D9 |

Alur unggah: validasi (ekstensi/ukuran/magic PDF) → simpan file `{sha256[:16]}.{ext}` → baris `documents` (`status=uploaded`) + `ingestion_jobs` (`pending`) → `202 {document, job_id}` → background job → `status=completed`, `progress=100`, `stage=ready`.

## Hasil verifikasi

`tests/integration/test_admin_documents.py` (19 test) memakai PostgreSQL hasil migrasi, Chroma **persistent sementara** per test, embedder & PDF parser palsu; `tests/unit/test_ingestion_utils.py` (4 test) menguji validasi tanpa DB.

- **Unggah MD → ready:** 202 `status=uploaded` → detail `status=ready`, `chunk_count>0`, `last_job` `completed`/`ready`/`100`, chunk menyimpan `pasal="Pasal 1"`, vektor Chroma = `chunk_count`, file tersimpan di `UPLOAD_DIR`, BM25 pkl ada dan berisi jumlah chunk yang sama serta dapat dicari.
- **Unggah PDF:** parser dipanggil dan dokumen menjadi `ready` (`source_type=upload_pdf`).
- **Validasi:** `.docx`, PDF tanpa magic `%PDF-`, file kosong, file > batas → 422 `INVALID_FILE`; isi identik → 409 `DOCUMENT_EXISTS` + `details.document_id`.
- **Kegagalan parse:** job & dokumen `failed`, `error_message` memuat `RuntimeError` dan pesan parser.
- **Nonaktif:** `PATCH is_active=false` → metadata `is_active=false` pada semua vektor dan BM25 pkl dihapus (dokumen keluar dari retrieval dense maupun sparse); aktivasi ulang membangun BM25 kembali.
- **Hapus:** 204 → vektor Chroma 0, BM25 pkl hilang, baris `chunks` 0, `GET` berikutnya 404.
- **Reindex:** ganti metode ke `recursive` → chunk lama diganti (total = `chunk_count`, semua `method=recursive`); reindex ditolak 409 `JOB_IN_PROGRESS` bila masih ada job aktif.
- **Ganti file:** `PUT /file` → sha256 berubah, dokumen `ready`, chunk berisi teks baru.
- **Daftar:** filter `q`, `category`, `status` dan paginasi `page/size` benar; `PATCH {}` → 422 `INVALID_BODY`; job/dokumen tak dikenal → 404.
- **RBAC:** tanpa token 401, token user biasa 403 untuk semua endpoint `/admin/*`.
- **Impor korpus:** dua kali impor → `imported=1` lalu `skipped=1`; `--force` memproses ulang tanpa menduplikasi chunk; `source_type=corpus_md`; BM25 berisi seluruh chunk.
- Quality gate: ruff + format lulus, mypy bersih (91 file), pytest **388 passed** (4 `slow` di-deselect).

## Cara menjalankan

```bash
cd backend
uv run python -m app.scripts.import_corpus --method hierarchical   # impor massal
uv run python -m app.scripts.import_corpus --method all --limit 3  # uji cepat
uv run fastapi dev app/main.py   # lalu POST /api/v1/admin/documents (multipart)
```

## Keterbatasan

- Job berjalan di proses API (`BackgroundTasks` + satu sesi per job), belum memakai antrean eksternal; restart proses di tengah job meninggalkan `status=running`. Antrean/worker terpisah dicatat untuk TASK-27.
- `BackgroundTasks` menjalankan job **setelah** respons dikirim tetapi tetap di event loop yang sama; pekerjaan berat (chunking, embedding, Chroma) sudah dipindah ke threadpool, namun job panjang menahan satu koneksi DB per job.
- PDF nyata membutuhkan `LLAMA_CLOUD_API_KEY`; tanpa kunci job langsung `failed` dengan pesan jelas (diuji dengan parser palsu).
- BM25 dibangun ulang penuh untuk satu metode setiap ada perubahan dokumen; cukup untuk korpus ±300 dokumen, tetapi O(n) tokenisasi per perubahan.
- Model embedding tetap `BAAI/bge-m3` di CPU: impor 263 dokumen memerlukan waktu lama (lihat TASK-05).
- `chunk_count` hanya menghitung chunk metode terakhir yang diproses untuk dokumen tersebut.
