# TASK-19 · Hardening backend

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `app/core/errors.py` | Handler seragam untuk `RequestValidationError`, `StarletteHTTPException`, dan exception tak terduga |
| `app/core/logging.py` | `configure_logging()` (structlog JSON, timestamp ISO UTC, merge contextvars) + `bind_request_id`/`clear_request_context` |
| `app/core/middleware.py` | `RequestContextMiddleware`: request id aman, `request.state.request_id`, header `X-Request-ID`, log `request.completed`/`request.failed` dengan `duration_ms` |
| `app/main.py` | Middleware dipasang (CORS di lapisan terluar), logging dikonfigurasi saat aplikasi dibuat, lima exception handler terdaftar |
| `app/core/config.py`, `rag/config.py`, `rag/generation/llm.py` | `LLM_TIMEOUT_SECONDS` dan `LLM_MAX_RETRIES` (default 60 detik / 2 retry) diteruskan ke `ChatOpenAI` |
| `app/openapi_export.py` | `python -m app.openapi_export` menulis `docs/openapi.json` |
| `.env.example` | Contoh dua variabel LLM baru |

### Perilaku

- **Request id:** header `X-Request-ID` dari klien dipakai ulang hanya jika cocok `^[A-Za-z0-9._-]{1,64}$`; selain itu dibuat `uuid4().hex`. Respons selalu memuat header tersebut. Contextvars dibersihkan di akhir request sehingga log berikutnya tidak memakai id lama.
- **Log:** JSON satu baris per event, memuat `event`, `level`, `timestamp`, `request_id`, serta field kontekstual (method, path, status_code, duration_ms). `logger.exception` tetap menyertakan traceback.
- **Error seragam:** semua jalur sekarang mengembalikan `{error: {code, message, details}}`:
  - 422 validasi → `VALIDATION_ERROR`, `details` = daftar error Pydantic.
  - 404/405/401/403 dari framework → `NOT_FOUND`/`METHOD_NOT_ALLOWED`/`UNAUTHORIZED`/`FORBIDDEN`; header seperti `WWW-Authenticate`/`Allow` dipertahankan.
  - 500 tak terduga → `INTERNAL_ERROR`, `details.request_id`, traceback dicatat via structlog.
  - `ApiError` dan rate limit tetap memakai kode spesifik (`INVALID_CREDENTIALS`, `RATE_LIMITED`, …).
- **CORS:** hanya origin di `CORS_ORIGINS` yang mendapat `Access-Control-Allow-Origin`; preflight origin asing ditolak 400.
- **LLM:** timeout dan jumlah retry kini dapat diatur lewat `.env` dan dipakai jalur chat maupun evaluasi online.
- **OpenAPI:** `docs/openapi.json` dihasilkan dari `app.openapi()`; test memeriksa berkas ini memuat path publik utama.

## Hasil verifikasi

Perintah yang dijalankan dari `backend/`:

```bash
uv run ruff check .                  # All checks passed!
uv run ruff format --check .         # exit 0
uv run mypy app rag eval             # Success: no issues found in 110 source files
uv run pytest --cov=rag -q           # 449 passed, 4 deselected
                                     # TOTAL coverage rag/: 2243 stmt, 86 miss, 96%
uv run python -m app.openapi_export  # docs/openapi.json (27 path /api/v1)
```

Test baru:

- `tests/unit/test_logging.py` (6): konfigurasi JSON + merge contextvars, `request_id` muncul di record, context dibersihkan, regex header aman, default `LLM_TIMEOUT_SECONDS`/`LLM_MAX_RETRIES`.
- `tests/unit/test_openapi_export.py` (2): hasil ekspor sama dengan `app.openapi()` dan berkas `docs/openapi.json` memuat path inti.
- `tests/integration/test_hardening.py` (8): request id dibuat/dipakai ulang/ditolak bila tidak aman, log `request.completed` memuat `request_id` + status + path, error validasi/404 memakai bentuk seragam, CORS origin diizinkan vs asing, handler 500 memuat `details.request_id`.
- `tests/unit/test_generation.py` + `tests/unit/test_config.py`: timeout/retry LLM dari env dan diteruskan ke model.

## Cara menjalankan

```bash
cd backend
uv run python -m app.openapi_export                 # tulis docs/openapi.json
uv run python -m app.openapi_export --output /tmp/openapi.json

# contoh log JSON
uv run fastapi dev app/main.py
curl -H 'X-Request-ID: demo-1' localhost:8000/api/v1/health
```

## Keterbatasan

- Log selalu JSON, termasuk saat development; belum ada saklar teks berwarna.
- `X-Request-ID` hanya menyatukan log aplikasi; uvicorn/akses log masih memakai format bawaannya.
- Handler 500 baru teruji lewat pemanggilan langsung, bukan route sungguhan, karena `httpx.ASGITransport` meneruskan exception server pada test.
- `docs/openapi.json` harus dibuat ulang setiap kali kontrak API berubah (test hanya memeriksa keberadaan path inti, bukan kesamaan penuh).
- Timeout/retry LLM hanya berlaku untuk jalur LangChain; proses evaluasi RAGAS tetap mengikuti timeout library-nya.
