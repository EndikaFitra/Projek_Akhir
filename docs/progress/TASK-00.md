# TASK-00 · Scaffolding repository

**Status:** selesai · **Branch:** `feat/TASK-00-scaffolding` · **Tanggal:** 2026-10-22

## Ringkasan

| Area | Isi |
|---|---|
| Root | `.env.example` (sesuai TECH_STACK § 5), `.gitignore` ditambah `artifacts/`, `.env*` (kecuali `.env.example`), `node_modules/`, `data/venv/`, `*.db`, `*.db.bak`, `hf_cache/` |
| `backend/` | uv, Python 3.12 (`.python-version`), seluruh dependency TECH_STACK § 2 + grup `dev` & `eval` (default-groups), `torch` CPU, `uv.lock` (219 paket). Kerangka `app/`, `rag/`, `eval/`, `tests/{unit,integration,fixtures}` sesuai ARCHITECTURE § 3. `app/main.py` minimal (tanpa endpoint). Smoke test di `tests/unit/test_smoke.py` |
| Konfigurasi Python | ruff (line 100, py312, `E,F,I,UP,B,SIM,ASYNC,RUF`), mypy (default untuk `app`, `strict` untuk `rag.*` & `eval.*`), pytest (`asyncio_mode=auto`, marker `slow` dikecualikan default, `--strict-markers`) |
| `frontend/` | Vite React-TS (strict + `noUncheckedIndexedAccess`), Tailwind v4 (`@tailwindcss/vite`), shadcn/ui (`components.json`, `button`), ESLint flat + Prettier, vitest + jsdom + Testing Library + msw, alias `@/*`, proxy dev `/api → :8000`, script `lint`, `typecheck`, `test`, `gen:api`. Kerangka `src/{api,features/*,layouts,lib,components/ui}` |

## Cara menjalankan

Prasyarat: `uv` dan `pnpm` (terpasang di `~/.local/bin`; tambahkan ke `PATH`).

```bash
cd backend && uv sync
uv run ruff check . && uv run ruff format --check . && uv run mypy app rag eval && uv run pytest

cd frontend && pnpm install
pnpm lint && pnpm typecheck && pnpm test && pnpm build
pnpm dev   # http://localhost:5173
```

## Hasil quality gate

| Gate | Hasil |
|---|---|
| `ruff check` / `ruff format --check` | lulus / 27 file sudah terformat |
| `mypy app rag eval` | tidak ada issue (21 file) |
| `pytest` | 2 passed |
| `pnpm lint` / `pnpm typecheck` | lulus |
| `pnpm test` | 1 passed |
| `pnpm build` | lulus |

Versi terkunci dicatat di [TECH_STACK.md](../TECH_STACK.md) § 6.

## Keterbatasan / catatan

- `langchain-core` 1.x dan `ragas` 0.4.x adalah versi mayor baru. API-nya wajib diverifikasi ke dokumentasi resmi pada TASK-03+ dan TASK-10.
- `torch` memakai wheel CPU. Untuk GPU, hapus `[tool.uv.sources] torch` lalu jalankan `uv lock`.
- `pnpm gen:api` belum dijalankan karena butuh backend aktif (TASK-01+).
- `openapi-typescript` hanya mendeklarasikan peer TypeScript 5; proyek memakai TS 6. Ini cuma peringatan peer.
- Dockerfile, `core/config.py`, dan Alembic dikerjakan di TASK-01.
