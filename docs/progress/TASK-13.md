# TASK-13 · Model DB & migrasi

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `app/models/enums.py` | Enum `StrEnum`: `UserRole`, `SourceType`, `DocumentStatus`, `ChunkMethod`, `MessageRole`, `MessageStatus`, `RunType` |
| `app/models/mixins.py` | `TimestampMixin` (`created_at`/`updated_at` timestamptz, default `now()` di server + Python) dan `enum_column()` (native PG enum menyimpan *value*, bukan nama anggota) |
| `app/models/user.py` | `users` (email unik, role, is_active, last_login_at) dan `refresh_tokens` (sha256 unik, expires_at, revoked_at, FK cascade) |
| `app/models/document.py` | `documents` (doc_key unik, source_type/status/chunking_method enum, sha256 terindeks, chunk_count, uploaded_by FK `SET NULL`), `ingestion_jobs` (progress 0–100 via CHECK, log jsonb), `chunks` (PK `id` string = chunk_id, index `(document_id, method, index)` dan `(method)`) |
| `app/models/chat.py` | `chat_sessions` (soft delete, index `(user_id, updated_at)`), `messages` (role/status enum, citations jsonb default `[]`, latency/usage jsonb), `message_contexts` (rank, dense_rank, bm25_rank, rrf_score, snapshot), `feedback` (unik per pesan, rating CHECK `IN (1,-1)`) |
| `app/models/evaluation.py` | `evaluation_runs` (run_type enum, run_key unik, methods `text[]`, config/summary jsonb) dan `evaluation_results` (metrik jsonb, FK `messages` `SET NULL`) |
| `alembic/versions/0001_initial_schema.py` | Migrasi tulis tangan: 7 tipe enum dibuat sekali di awal, 11 tabel, seluruh index/constraint bernama sesuai konvensi `Base.metadata`; downgrade menghapus tabel lalu tipe enum |
| `tests/unit/test_models.py` | 10 test: daftar tabel, PK, FK cascade, enum values, CHECK constraint, jsonb default, timestamp tz, index |
| `tests/integration/test_migrations.py` | Membuat database sementara `rag_migrations_test_<hex>`, menjalankan `alembic upgrade head` → cek 11 tabel + 7 enum → `alembic downgrade base` → cek tabel & enum hilang, lalu drop database. Skip otomatis bila PostgreSQL tidak tersedia |

## Hasil verifikasi

- `alembic upgrade head` sukses pada database sementara **dan** database dev `rag` (revision `0001 (head)`, 11 tabel + `alembic_version`).
- `alembic downgrade base` sukses pada database sementara: hanya `alembic_version` tersisa, seluruh tipe enum terhapus.
- `alembic check` → **"No new upgrade operations detected."** (metadata ORM dan migrasi identik; aman untuk autogenerate berikutnya).
- Quality gate: ruff + format lulus, mypy bersih (69 file), pytest **334 passed** (4 `slow` di-deselect).

## Keputusan

- PK UUIDv4 (Python 3.12 belum punya `uuid7`); nilai status yang tidak ditentukan spesifikasi memakai varchar dengan default terdokumentasi (lihat PRD D8).
- Semua tabel memakai `created_at`/`updated_at` sesuai konvensi skema, termasuk `message_contexts`, `feedback`, dan `evaluation_results`.
- `documents.sha256` sengaja **tidak unik** (spesifikasi hanya menandai `doc_key` unik); aturan 409 duplikat ditegakkan di service layer TASK-16 dengan index untuk pencarian cepat.

## Keterbatasan

- Belum ada seed admin — dijadwalkan TASK-14 (`ADMIN_EMAIL`/`ADMIN_PASSWORD`).
- `ingestion_jobs.status/stage` dan `evaluation_runs.status` belum enum DB; nilai valid dijaga service layer.
