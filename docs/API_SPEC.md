# Spesifikasi REST API

- Base URL: `/api/v1`. JSON, `snake_case`. OpenAPI otomatis di `/docs` & `/openapi.json` (frontend generate tipe dari sini).
- Auth: header `Authorization: Bearer <access_token>`.
- Setiap respons memiliki header `X-Request-ID` (nilai dari klien dipakai ulang bila aman; jika tidak, dibuat UUID). Nilai ini juga muncul di log terstruktur dan pada `details.request_id` error 500.
- Skema OpenAPI diekspor ke [`docs/openapi.json`](openapi.json) dengan `cd backend && uv run python -m app.openapi_export` (frontend dapat memakai berkas ini bila tidak menjalankan server).
- Paginasi: `?page=1&size=20` → `{ "items": [...], "total": n, "page": 1, "size": 20 }`.
- Error seragam:

```json
{ "error": { "code": "DOCUMENT_NOT_FOUND", "message": "Dokumen tidak ditemukan", "details": null } }
```

| HTTP | Pemakaian |
|---|---|
| 400 | Validasi bisnis | 
| 401 | Token tidak ada/kedaluwarsa |
| 403 | Role tidak cukup / bukan pemilik |
| 404 | Resource tidak ada |
| 409 | Duplikat (email, sha256 dokumen) |
| 413 | File terlalu besar |
| 422 | Validasi skema (Pydantic) |
| 429 | Rate limit |

Kode error yang selalu ada: `VALIDATION_ERROR` (422 dari Pydantic, `details` berisi daftar error), `NOT_FOUND`/`METHOD_NOT_ALLOWED`/`UNAUTHORIZED`/`FORBIDDEN` (dari framework), `RATE_LIMITED` (429), dan `INTERNAL_ERROR` (500 tak terduga, `details.request_id` menunjuk log terkait). Endpoint yang memakai `ApiError` tetap memakai kode spesifiknya.

## 1. Health
| Method | Path | Auth | Keterangan |
|---|---|---|---|
| GET | `/health` | – | `{status, db, chroma, bm25_loaded, active_method}` |

## 2. Auth
| Method | Path | Auth | Body → Response |
|---|---|---|---|
| POST | `/auth/login` | – | `{email, password}` → `{access_token, refresh_token, token_type, user}` (rate limit 5/menit/IP) |
| POST | `/auth/refresh` | – | `{refresh_token}` → token baru (rotasi) |
| POST | `/auth/logout` | user | `{refresh_token}` → 204 |
| GET | `/auth/me` | user | → `UserOut` |
| PATCH | `/auth/me/password` | user | `{old_password, new_password}` → 204 |

`UserOut = {id, email, full_name, role, is_active, created_at, last_login_at}`

## 3. Chat (role `user` & `admin`)
| Method | Path | Keterangan |
|---|---|---|
| GET | `/chat/sessions` | Daftar sesi milik user (paginasi, urut `updated_at` desc) |
| POST | `/chat/sessions` | `{title?}` → sesi baru |
| GET | `/chat/sessions/{id}` | Detail + seluruh messages |
| PATCH | `/chat/sessions/{id}` | `{title}` |
| DELETE | `/chat/sessions/{id}` | Soft delete → 204 |
| POST | `/chat/sessions/{id}/messages` | `{content}` → **SSE stream** (rate limit 20/menit/user) |
| POST | `/chat/messages/{id}/feedback` | `{rating: 1 \| -1, comment?}` |

### SSE event stream (`text/event-stream`)

```text
event: start
data: {"message_id":"…","session_id":"…"}

event: token
data: {"delta":"Berdasarkan "}

event: citations
data: {"citations":[{"n":1,"doc_id":"peraturan-akademik-2024","title":"…","bab":"BAB V","pasal":"Pasal 25","ayat":"(2)","snippet":"…","chunk_id":"…"}]}

event: done
data: {"message_id":"…","latency_ms":{"retrieval":210,"generation":3400,"total":3650}}

event: error
data: {"code":"LLM_UNAVAILABLE","message":"…"}
```

Pesan user disimpan sebelum streaming; pesan assistant disimpan saat `done` (atau `status=error`). Judul sesi diisi otomatis dari 60 karakter pertama pertanyaan pertama.

## 4. Admin — Dokumen (role `admin`)
| Method | Path | Keterangan |
|---|---|---|
| GET | `/admin/documents` | Filter `?q=&status=&category=&method=` |
| POST | `/admin/documents` | `multipart/form-data`: `file` (pdf/md, ≤ 50 MB), `title?`, `category?`, `year?`, `chunking_method?` → 202 `{document, job_id}` |
| GET | `/admin/documents/{id}` | Detail + job terakhir |
| PUT | `/admin/documents/{id}/file` | Ganti file → reindex (202) |
| PATCH | `/admin/documents/{id}` | `{title?, category?, year?, is_active?}` |
| DELETE | `/admin/documents/{id}` | Hapus DB + Chroma + rebuild BM25 → 204 |
| POST | `/admin/documents/{id}/reindex` | `{chunking_method?}` → 202 |
| GET | `/admin/documents/{id}/chunks` | Pratinjau chunk (paginasi) |
| GET | `/admin/jobs/{job_id}` | Status job: `{status, stage, progress, error_message}` |

## 5. Admin — Pengguna
| Method | Path | Keterangan |
|---|---|---|
| GET | `/admin/users` | `?q=&role=&is_active=` |
| POST | `/admin/users` | `{email, full_name, password, role}` |
| PATCH | `/admin/users/{id}` | `{full_name?, role?, is_active?}` (admin tidak bisa menonaktifkan / menurunkan dirinya sendiri) |
| POST | `/admin/users/{id}/reset-password` | `{new_password}` |
| DELETE | `/admin/users/{id}` | 204 |

## 6. Admin — Monitoring & Evaluasi
| Method | Path | Keterangan |
|---|---|---|
| GET | `/admin/stats` | `{documents, chunks, users, questions_today, avg_latency_ms, positive_feedback_ratio, questions_per_day:[…]}` |
| GET | `/admin/conversations` | Log semua pesan (filter user/tanggal/rating) |
| GET | `/admin/conversations/{message_id}` | Detail: pertanyaan, rewritten query, konteks + skor, jawaban |
| GET | `/admin/evaluations` | Daftar run (offline hasil eksperimen yang diimpor + online) |
| GET | `/admin/evaluations/{id}` | Ringkasan + hasil per metode/metrik |
| POST | `/admin/evaluations/online` | `{sample_size}` → 202, evaluasi Faithfulness & Answer Relevancy |
| POST | `/admin/evaluations/import` | `{run_key}` → impor `artifacts/experiments/{run_key}/summary` |
| GET | `/admin/settings` / PATCH | `{active_chunking_method, available_methods:[…]}` (baca/ubah metode aktif; PATCH 409 `METHOD_NOT_INDEXED` bila metode belum punya chunk pada dokumen aktif) |
