# TASK-01 · Infrastruktur Docker & koneksi

**Status:** selesai · **Branch:** `feat/TASK-01-infra` · **Tanggal:** 2026-11-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `docker-compose.yml` | Project `pens-rag`. `postgres` (`postgres:16-alpine`, 5432, volume `pgdata`, healthcheck `pg_isready`). `chroma` (`chromadb/chroma:1.5.9`, sama dengan versi client, 8001→8000, volume `chromadata:/data`, healthcheck ke `/api/v2/heartbeat` lewat bash `/dev/tcp` karena image tidak punya curl). `backend` (8000, `.env` opsional, URL DB/Chroma diarahkan ke nama service, mount `./artifacts`, `./data:ro`, `hf_cache`). `frontend` (nginx, 5173→80) |
| `backend/Dockerfile` | `python:3.12-slim` + uv 0.13.5, `uv sync --frozen --no-dev --no-group eval`, dependency di-cache sebagai layer sendiri, `fastapi run` di port 8000 |
| `frontend/Dockerfile` + `nginx.conf` | Multi-stage: build pakai pnpm, lalu disajikan nginx. Fallback SPA, proxy `/api/` ke `backend:8000` dengan `proxy_buffering off` (untuk SSE) |
| `app/core/config.py` | `Settings` (pydantic-settings) berisi semua variabel `.env.example`. `CORS_ORIGINS` dari string dipisah koma atau JSON list. Secret disimpan sebagai `SecretStr`. `ARTIFACTS_DIR` relatif di-resolve terhadap `backend/`. Fungsi `get_settings()` di-cache |
| `app/db/` | `session.py` (async engine, `async_sessionmaker`, `get_db`), `base.py` (`DeclarativeBase` + naming convention), `chroma.py` (`HttpClient` di-cache) |
| Alembic | Template async; `env.py` membaca URL dari `get_settings()` dan memakai `target_metadata = Base.metadata`. Belum ada migrasi (dibuat di TASK-13) |
| `GET /api/v1/health` | Router tipis (`api/v1/health.py`), logika di `services/health.py`. DB dicek dengan `SELECT 1` dan Chroma dengan `heartbeat()` (di thread terpisah). Keduanya paralel dengan timeout 3 detik. `bm25_loaded` = ada/tidaknya `{ARTIFACTS_DIR}/bm25/{active_method}.pkl`. Middleware CORS dari `CORS_ORIGINS` |
| Test | `tests/unit/test_config.py`, `tests/unit/test_health.py` (kasus ok & degraded, pengecekan di-mock, tanpa DB/Chroma nyata) |

## Cara menjalankan

```bash
docker compose up -d postgres chroma
cd backend && uv run alembic upgrade head
uv run fastapi dev app/main.py           # http://localhost:8000/api/v1/health

# Full stack dari image
docker compose up -d --build             # backend :8000, frontend :5173
```

## Hasil

- Quality gate backend: ruff lulus, mypy tanpa issue (29 file), pytest **17 passed**.
- `alembic upgrade head`: sukses (no-op).
- `/health` dari `fastapi dev`, dari container backend, dan lewat proxy nginx (`:5173/api/v1/health`):
  `{"status":"ok","db":"ok","chroma":"ok","bm25_loaded":false,"active_method":"hierarchical"}`
- Fallback SPA nginx (`/admin/foo`) mengembalikan 200.
- Ukuran image: backend 2,81 GB (torch CPU + sentence-transformers), frontend 74 MB.

## Keputusan / keterbatasan

- `/health` **selalu mengembalikan HTTP 200**. Status ditentukan dari body (`status: ok|degraded`), supaya healthcheck tetap bisa membaca rincian per komponen.
- Docker di mesin dev memakai **builder klasik (tanpa BuildKit/buildx)**, jadi Dockerfile sengaja tidak memakai `RUN --mount` atau heredoc. Akibatnya build backend tidak memakai cache uv antar-build. Bisa dioptimalkan di TASK-27 bila BuildKit tersedia.
- Image backend belum memuat grup `eval` dan model bge-m3. Model diunduh ke volume `hf_cache` saat pertama dipakai.
- Konfigurasi nginx masih dasar; hardening dikerjakan di TASK-27.
