# TASK-27 · Deployment

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

> Catatan urutan: TASK-26 (E2E + UAT) belum dapat dijalankan karena `LLM_API_KEY` masih kosong dan korpus produk belum lengkap, sehingga TASK-27 dikerjakan lebih dulu. TASK-26 tetap terbuka.

## Ringkasan

Stack produksi dipisahkan dari compose pengembangan: backend menjadi image multi-stage dengan entrypoint yang menjalankan migrasi, frontend disajikan nginx sebagai SPA, dan `docker-compose.prod.yml` hanya mengekspos frontend (default `:8080`) serta backend di loopback. Semua service memiliki healthcheck; admin dibuat otomatis dari `ADMIN_EMAIL`/`ADMIN_PASSWORD`; korpus diimpor lewat service satu-kali `corpus` (profile `init`).

| Berkas | Isi |
|---|---|
| `backend/Dockerfile` | Dua stage: builder `uv sync --frozen --no-dev` (termasuk group `eval` agar evaluasi online tersedia) → runtime `python:3.12-slim` berisi `/app/.venv` + kode; `HEALTHCHECK` memanggil `/api/v1/health`; nonaktifkan bytecode runtime |
| `backend/docker-entrypoint.sh` | `alembic upgrade head` lalu `exec "$@"`; dipakai juga oleh service `corpus` |
| `backend/.dockerignore` | Mengecualikan venv, cache, tests, data/artifacts, `.env`, log |
| `frontend/.dockerignore` | Mengecualikan `node_modules`, `dist`, coverage, `.env`, log |
| `docker-compose.prod.yml` | PostgreSQL + ChromaDB (tanpa port host), backend (port loopback), frontend nginx, service `corpus` profile `init`; volume persisten `pgdata`, `chromadata`, `hf_cache`, plus bind `./artifacts` dan `./data:ro` |
| `frontend/Dockerfile`, `frontend/nginx.conf` | Sudah ada sejak TASK-01 (multi-stage pnpm → nginx, proxy `/api`, SSE `proxy_buffering off`, `client_max_body_size 50m`); tidak diubah pada task ini |

## Konfigurasi produksi

- `APP_ENV=production`, `DATABASE_URL` dibangun dari `POSTGRES_*`, `CHROMA_HOST=chroma`, `CHROMA_PORT=8000`, `ARTIFACTS_DIR=/artifacts`, `UPLOAD_DIR=/artifacts/uploads`.
- `CORS_ORIGINS` dapat di-override lewat `.env`; default `http://localhost:8080` (SPA memakai proxy nginx sehingga CORS umumnya tidak terpakai).
- Port host: `FRONTEND_PORT` (default 8080), `BACKEND_PORT` (default 8000, hanya `127.0.0.1`).
- `COMPOSE_PROJECT_NAME` dapat mengganti nama project (default `pens-rag-prod`) agar volume terpisah dari stack pengembangan.
- `.env` bersifat opsional (`required: false`); tanpa `.env`, nilai default dipakai (hanya untuk uji, **bukan** produksi).
- Service `corpus` memakai `IMPORT_METHOD` (default `hierarchical`) dan meneruskan argumen tambahan, mis. `--limit 1` atau `--method all`.

## Hasil verifikasi (2026-12-03)

Build:

```bash
docker compose -f docker-compose.prod.yml build   # exit 0
# pens-rag-prod-backend  3.25 GB (termasuk group eval)
# pens-rag-prod-frontend 75.4 MB
docker compose -f docker-compose.prod.yml config  # exit 0
```

Uji stack terisolasi (project `pens-rag-prodtest`, port 18000/18080 karena 8000 dipakai service lain; volume baru; **artifacts host diganti direktori kosong** agar menyerupai clean clone):

```bash
COMPOSE_PROJECT_NAME=pens-rag-prodtest BACKEND_PORT=18000 FRONTEND_PORT=18080 \
  docker compose -f docker-compose.prod.yml -f /tmp/opencode/prod-artifacts-override.yml up -d --wait
```

Hasil:

- Semua container `healthy` (postgres, chroma, backend, frontend) — `up_exit=0`.
- `GET /` → 200 HTML SPA; `GET /admin/evaluation` → 200 (fallback SPA).
- `GET /api/v1/health` lewat nginx → `{"status":"ok","db":"ok","chroma":"ok","bm25_loaded":false,"active_method":"hierarchical"}` (false karena artifacts kosong).
- Log backend: `alembic upgrade head` berjalan (entrypoint), startup mencatat `auth.admin_seeded` untuk `admin@pens.ac.id`, lalu server siap.
- `POST /api/v1/auth/login` dengan admin default → 200 + token (setelah `SECRET_KEY` default 9 byte, muncul peringatan `InsecureKeyLengthWarning`; produksi wajib menggantinya).
- Impor korpus satu dokumen:
  ```bash
  COMPOSE_PROJECT_NAME=pens-rag-prodtest docker compose -f docker-compose.prod.yml \
    -f /tmp/opencode/prod-artifacts-override.yml run --rm corpus \
    python -m app.scripts.import_corpus --method hierarchical --limit 1
  ```
  → `imported=1 skipped=0 failed=0`, `ingestion.ready chunks=8`, file `bm25/hierarchical.pkl` + `corpus/` dibuat.
- Setelah impor: health `bm25_loaded:true`; `GET /admin/stats` → `documents=1, chunks=8, users=1`; daftar dokumen menampilkan dokumen `corpus_md` dengan 8 chunk.
- Stack uji dimatikan dengan `down -v`; container/volume project uji hilang, stack pengembangan (`pens-rag-postgres-1`, `pens-rag-chroma-1`) tetap berjalan.

## Cara menjalankan

```bash
cp .env.example .env
# isi minimal SECRET_KEY (>= 32 byte), ADMIN_EMAIL, ADMIN_PASSWORD, LLM_API_KEY
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml exec backend python -m app.scripts.seed_admin  # opsional, startup sudah melakukannya
docker compose -f docker-compose.prod.yml run --rm corpus                                # impor korpus penuh
```

Buka `http://<host>:8080` (atau `FRONTEND_PORT`). Migrasi diterapkan otomatis setiap backend/corpus start.

## Keterbatasan

- Uji clean-clone memakai default env (tanpa `.env`), bukan `.env` produksi sungguhan; `SECRET_KEY`/`ADMIN_PASSWORD` default hanya untuk uji.
- Impor korpus diuji dengan `--limit 1` (8 chunk). Impor 303 dokumen penuh belum dijalankan di stack produksi karena embedding bge-m3 di CPU membutuhkan waktu lama; perintahnya sama tanpa `--limit`.
- Image backend menyertakan group `eval` (ragas, pandas, scipy, matplotlib) sehingga berukuran 3,25 GB; evaluasi online tetap gagal saat ini karena masalah impor `ragas` (lihat TASK-10/18).
- Container berjalan sebagai root agar bind-mount `./artifacts` dan volume HuggingFace dapat ditulis; hardening non-root belum dilakukan.
- Tidak ada TLS/ingress di compose; produksi perlu reverse proxy/TLS di depan port 8080.
- Healthcheck backend menganggap 200 sebagai sehat meskipun status agregat `degraded`; `bm25_loaded` dan `active_method` perlu diperiksa manual.
- TASK-26 belum dijalankan sehingga skenario E2E/UAT untuk stack produksi belum tercatat.
