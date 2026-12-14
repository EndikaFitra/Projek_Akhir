# Konvensi Kode & Definition of Done

## 1. Python (backend/)
- Python 3.12, type hints penuh, `mypy --strict` untuk `rag/` dan `eval/`; `app/` minimal `mypy` default tanpa error.
- `ruff` (lint + format, line length 100, rules: `E,F,I,UP,B,SIM,ASYNC,RUF`).
- Async di layer web (`async def` endpoint, `AsyncSession`). Operasi CPU-bound (embedding, BM25) → `run_in_threadpool`/executor, jangan blokir event loop.
- Lapisan: `api` (router tipis) → `services` (logika) → `repositories` (DB). Router tidak boleh query DB langsung.
- Pydantic v2 untuk semua I/O API; jangan kembalikan ORM object langsung.
- Konfigurasi hanya lewat `core/config.py` (`Settings`) dan `rag/config.py` (`RAGConfig`).
- Logging: `structlog`, sertakan `request_id`, `user_id`, `stage`, `duration_ms`. Jangan log password/token/isi API key.
- Docstring untuk fungsi publik di `rag/` (Google style), komentar hanya untuk bagian non-trivial.
- Error domain → exception khusus (`DocumentNotFound`, …) → dipetakan ke format error API di satu exception handler.

## 2. TypeScript (frontend/)
- `strict: true`, tanpa `any` (gunakan `unknown` + narrowing).
- ESLint (typescript-eslint, react-hooks) + Prettier.
- Komponen fungsi + hooks; nama file komponen `PascalCase.tsx`, hooks `useXxx.ts`.

## 3. Testing

| Area | Tool | Minimal |
|---|---|---|
| `rag/chunking` | pytest | Setiap chunker: tidak ada teks hilang (gabungan chunk ⊇ teks normal), batas token dipatuhi, metadata pasal benar pada fixture `peraturan-akademik-2024` |
| `rag/retrieval` | pytest | RRF (kasus urutan & tie), BM25 tokenizer (`Pasal 12` tetap token), hybrid dengan store palsu |
| `rag/generation` | pytest | Parser sitasi, prompt builder; LLM di-mock |
| `app/api` | pytest + httpx `AsyncClient` | Auth, RBAC (user tidak bisa akses `/admin/*` & sesi user lain), CRUD dokumen/pengguna, SSE |
| DB | PostgreSQL test (docker / testcontainers) | Migrasi `upgrade head` → `downgrade base` berhasil |
| Frontend | vitest + Testing Library + msw | Login flow, render chat + sitasi, tabel dokumen + status |

- Test tidak boleh memanggil API LLM/LlamaParse sungguhan (mock). Test integrasi yang butuh model nyata diberi marker `@pytest.mark.slow` dan tidak jalan di CI default.
- Coverage `rag/` ≥ 70%.

## 4. Git
- Branch: `feat/TASK-XX-short-desc`, `fix/…`, `docs/…`.
- Conventional Commits: `feat(rag): add semantic chunker`, `fix(api): …`, `test: …`, `docs: …`.
- Jangan commit: `.env`, `artifacts/`, model cache, `node_modules`, `data/venv`, file DB. Tambahkan ke `.gitignore` di TASK-00.

## 5. Definition of Done (setiap task)
1. Acceptance criteria di [TASKS.md](TASKS.md) terpenuhi.
2. Quality gate lulus:
   ```bash
   cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app rag eval && uv run pytest
   cd frontend && pnpm lint && pnpm typecheck && pnpm test
   ```
3. Tidak ada secret/hardcoded path absolut.
4. Dokumentasi relevan di `docs/` diperbarui bila kontrak berubah (API, skema, config).
5. `docs/progress/TASK-XX.md` ditulis: ringkasan, cara menjalankan, hasil (angka bila ada), keterbatasan.
6. Checkbox task di `TASKS.md` dicentang.
