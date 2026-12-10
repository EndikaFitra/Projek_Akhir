# TASK-14 · Autentikasi & RBAC

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `app/core/security.py` | Argon2 (`pwdlib`), access token JWT HS256 (`sub`, `type`, `jti`, `iat`, `exp`), refresh token acak 48 byte — hanya SHA-256 hex yang disimpan, `decode_access_token` menolak signature/expiry/tipe yang salah |
| `app/core/errors.py` | `ApiError` + subclass (`UnauthorizedError`, `InvalidCredentialsError`, `InvalidRefreshTokenError`, `ForbiddenError`, `NotFoundError`, `InvalidPasswordError`) dengan handler JSON `{error:{code,message,details}}`; handler 429 untuk slowapi |
| `app/core/ratelimit.py` | `Limiter(key_func=get_remote_address)`; login dibatasi `5/minute` |
| `app/api/deps.py` | Alias `DbSession`, `AppSettings`, `BearerCredentials`, `CurrentUser` (Annotated) + `get_current_user` (401 bila token hilang/rusak/kedaluwarsa/user nonaktif) dan `require_role(*roles)` (403) |
| `app/repositories/users.py`, `refresh_tokens.py` | Query user by id/email (lowercase), insert user, insert token, lookup by hash, revoke, revoke-all |
| `app/services/auth.py` | `login` (stamp `last_login_at`, issue pair), `refresh` (rotasi: token lama dicabut), `logout` (idempoten), `change_password` (Argon2 baru + cabut semua refresh token), `seed_admin` (idempoten) |
| `app/schemas/auth.py` | `UserOut`, `LoginRequest` (email dinormalisasi lowercase), `TokenResponse`, `RefreshRequest`, `PasswordChangeRequest` (min 8) |
| `app/api/v1/auth.py` | `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout` (204), `GET /auth/me`, `PATCH /auth/me/password` (204) |
| `app/services/startup.py` + `app/scripts/seed_admin.py` | Seed admin dari `ADMIN_EMAIL`/`ADMIN_PASSWORD`; dijalankan best-effort saat startup dan bisa manual |
| `app/main.py` | Register handler `ApiError` + `RateLimitExceeded`, `app.state.limiter`, seed saat lifespan |

## Hasil verifikasi

- **16 test integrasi** (`tests/integration/test_auth_api.py`) pada PostgreSQL hasil migrasi (database sementara, transaksi di-rollback):
  - login sukses (email case-insensitive) → token pair + profil; refresh token tersimpan sebagai hash.
  - login salah password / email tidak dikenal / user nonaktif → 401 `INVALID_CREDENTIALS`.
  - `/auth/me` tanpa token, token rusak, token kedaluwarsa, user dinonaktifkan → 401 `UNAUTHORIZED`; token valid → 200.
  - rotasi refresh: token baru berbeda, token lama → 401 `INVALID_REFRESH_TOKEN`, token baru masih berlaku.
  - logout → 204 dua kali (idempoten), refresh token tidak dapat dipakai lagi.
  - ganti password: password lama salah → 400 `INVALID_PASSWORD`; sukses → 204, login lama gagal, login baru berhasil, refresh lama dicabut; password < 8 karakter → 422.
  - rate limit login: 5 percobaan pertama 401, percobaan ke-6 → 429 `RATE_LIMITED`.
  - `require_role(ADMIN)`: user biasa → 403 `FORBIDDEN`, admin → 200.
  - `seed_admin` idempoten (dipanggil dua kali → satu user, `created` hanya sekali) dan menyimpan Argon2.
- Seed nyata di database dev: `uv run python -m app.scripts.seed_admin` → `created`, dijalankan ulang → `already exists`; baris `users` berisi `admin@pens.ac.id` role `admin`.
- Quality gate: ruff + format lulus, mypy bersih (81 file), pytest **350 passed** (4 `slow` di-deselect).

## Cara menjalankan

```bash
cd backend
uv run python -m alembic upgrade head
uv run python -m app.scripts.seed_admin   # atau biarkan startup yang membuatnya
uv run fastapi dev app/main.py
```

## Keterbatasan

- `SECRET_KEY=change-me` (9 byte) memicu `InsecureKeyLengthWarning` dari PyJWT; isi `.env` dengan secret ≥ 32 byte sebelum produksi.
- Body error 422 (validasi Pydantic) dan `HTTPException` lain masih memakai format bawaan FastAPI; penyatuan format ada di TASK-19.
- Rate limit login memakai storage in-memory slowapi (per proses). Untuk multi-worker produksi perlu storage bersama; dicatat untuk TASK-19/27.
- Access token tidak dapat dicabut sebelum `exp` (30 menit default); logout hanya mencabut refresh token.
