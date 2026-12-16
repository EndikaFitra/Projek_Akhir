# Tech Stack

> Versi = **minimal**. Saat setup, gunakan rilis stabil terbaru yang kompatibel lalu kunci lewat lockfile (`uv.lock`, `pnpm-lock.yaml`). Verifikasi API library di dokumentasi resmi — jangan berasumsi dari memori, khususnya LangChain & RAGAS yang sering berubah.

## 1. Ringkasan

| Lapisan | Teknologi | Alasan |
|---|---|---|
| Frontend | React 19 + TypeScript + Vite + TailwindCSS 4 | Ditetapkan proposal; ekosistem matang |
| Backend | Python 3.12 + FastAPI | Ditetapkan proposal; async, OpenAPI otomatis, ekosistem AI Python |
| Relational DB | PostgreSQL 16 | Ditetapkan proposal |
| Vector DB | ChromaDB (server mode) | Ditetapkan proposal |
| Sparse index | `rank-bm25` (BM25Okapi) | Ringan, cukup untuk ± 20 rb chunk |
| Parsing PDF | MinerU Cloud API v4 (`httpx`) | Selaras dengan korpus awal (hasil MinerU); menggantikan `llama-cloud-services` (*deprecated*) |
| Chunking | LangChain text splitters | Ditetapkan proposal |
| Embedding | `BAAI/bge-m3` via `sentence-transformers` | Multibahasa, kuat untuk Indonesia, konteks 8k token |
| LLM | API OpenAI-compatible (default `gpt-4o-mini`) | Dapat diganti via env |
| Evaluasi | RAGAS | Ditetapkan proposal |
| Infra | Docker Compose | Reproducible |

> **Catatan Python:** mesin dev memakai Python 3.14, tetapi beberapa paket (torch, chromadb, ragas) bisa belum punya wheel. Gunakan **Python 3.12** via `uv python install 3.12` atau jalankan di container.

## 2. Backend (`backend/pyproject.toml`)

| Kategori | Paket | Catatan |
|---|---|---|
| Web | `fastapi[standard]`, `uvicorn` | `fastapi dev` untuk dev |
| Config | `pydantic>=2`, `pydantic-settings`, `python-dotenv` | Semua config dari env; `python-dotenv` dipakai entry point `rag`/`eval` yang tidak memuat Settings |
| ORM / migrasi | `sqlalchemy[asyncio]>=2`, `asyncpg`, `alembic` | |
| Auth | `pyjwt`, `pwdlib[argon2]` | Hindari `python-jose`/`passlib` (tidak terawat) |
| Upload | `python-multipart` | |
| Rate limit | `slowapi` | Login & chat |
| Streaming | `sse-starlette` | SSE untuk jawaban |
| RAG | `langchain-core`, `langchain-text-splitters`, `langchain-experimental` (SemanticChunker), `langchain-openai`, `langchain-huggingface` | |
| Vector | `chromadb` (client) | `HttpClient` ke server |
| Embedding | `sentence-transformers`, `torch` | `torch-backend = "auto"`: wheel CUDA bila driver NVIDIA terdeteksi, CPU bila tidak; `EMBEDDING_DEVICE` menimpa deteksi |
| Sparse | `rank-bm25` | |
| Parsing | MinerU Cloud API v4 (`httpx`) | Butuh `MINERU_API_KEY`; *presigned batch upload* → ZIP → Markdown |
| Tokenizer | `tiktoken` | Hitung token untuk ukuran chunk & biaya |
| Evaluasi | `ragas`, `datasets`, `pandas`, `scipy`, `matplotlib` | Grup dependency `eval` |
| Logging | `structlog` | JSON log |
| Dev | `ruff`, `mypy`, `pytest`, `pytest-asyncio`, `pytest-cov`, `factory-boy` | |

Package manager: **uv**. Background job: `FastAPI BackgroundTasks` + tabel status job (cukup untuk skala PA). Jika butuh antrean tahan-restart, opsi lanjutan: `arq` + Redis (catat dulu di sini sebelum menambah).

## 3. Frontend (`frontend/package.json`)

| Kategori | Paket |
|---|---|
| Build | `vite`, `typescript` (strict) |
| UI | `react`, `react-dom`, `tailwindcss` v4, `shadcn/ui` (Radix) , `lucide-react` |
| Routing | `react-router` v7 |
| Server state | `@tanstack/react-query` |
| Form & validasi | `react-hook-form`, `zod` |
| Tabel | `@tanstack/react-table` |
| Markdown jawaban | `react-markdown`, `remark-gfm` |
| Grafik | `recharts` |
| HTTP | `fetch` wrapper sendiri (+ SSE via `fetch` stream / `@microsoft/fetch-event-source` untuk header Authorization) |
| Tipe API | `openapi-typescript` (generate dari `/openapi.json`) |
| Test | `vitest`, `@testing-library/react`, `msw` |
| Lint | `eslint`, `prettier` |

Package manager: **pnpm**, Node 22 LTS ke atas.

> **Playwright (opsional, di luar dependency proyek).** `scripts/screenshots.py`
> memakai Playwright yang dipasang di venv terpisah untuk mengambil tangkapan layar
> `docs/screenshots/`. Tidak ditambahkan ke `pyproject.toml`/`package.json` karena
> hanya alat dokumentasi, bukan bagian pipeline atau CI.

## 4. Infrastruktur

| Service | Image | Port |
|---|---|---|
| postgres | `postgres:16-alpine` | 5432 |
| chroma | `chromadb/chroma` | 8001→8000 |
| backend | build `backend/Dockerfile` | 8000 |
| frontend | build `frontend/Dockerfile` (nginx static) | 5173 dev / 80 prod |

Volume persisten: `pgdata`, `chromadata`, `./artifacts` (BM25 index, hasil eksperimen), model cache HuggingFace (`hf_cache`).

## 5. Environment Variables (`.env.example`)

```dotenv
# App
APP_ENV=development
SECRET_KEY=change-me
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7
CORS_ORIGINS=http://localhost:5173
ADMIN_EMAIL=admin@pens.ac.id
ADMIN_PASSWORD=change-me

# Database
DATABASE_URL=postgresql+asyncpg://rag:rag@localhost:5432/rag
CHROMA_HOST=localhost
CHROMA_PORT=8001

# Models
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=
LLM_MODEL=gpt-4o-mini
LLM_TEMPERATURE=0
EMBEDDING_MODEL=BAAI/bge-m3
EMBEDDING_DEVICE=cpu
MINERU_API_KEY=
MINERU_API_BASE_URL=https://mineru.net/api/v4
MINERU_MODEL_VERSION=vlm
MINERU_LANGUAGE=auto

# RAG
ACTIVE_CHUNKING_METHOD=hierarchical   # diisi metode terbaik setelah eksperimen
RETRIEVAL_TOP_K_DENSE=20
RETRIEVAL_TOP_K_SPARSE=20
RETRIEVAL_FINAL_K=5
RRF_K=60
ARTIFACTS_DIR=../artifacts

# Evaluation (judge LLM, sebaiknya berbeda/lebih kuat dari generator)
EVAL_LLM_MODEL=gpt-4o
```

## 6. Log Perubahan Stack

| Tanggal | Perubahan | Alasan |
|---|---|---|
| 2026-10-22 | `torch` diambil dari index PyTorch CPU (`[tool.uv.sources]`, `https://download.pytorch.org/whl/cpu`) | Menghindari unduhan CUDA multi-GB; default `EMBEDDING_DEVICE=cpu`. GPU: hapus source tersebut lalu `uv lock` |
| 2026-12-05 | `torch` CPU → `torch-backend = "auto"` (CUDA 13 pada mesin ini) | Semantic chunking/embedding CPU butuh >5 jam; GPU memotong waktu secara signifikan. `auto` tetap memakai CPU di mesin tanpa NVIDIA. `EMBEDDING_DEVICE` tetap bisa menimpa |
| 2026-10-22 | Grup `dev` & `eval` dijadikan `default-groups` uv | `uv sync` langsung memasang tooling + dependensi evaluasi |
| 2026-10-22 | Versi terkunci (TASK-00): fastapi 0.159.1, sqlalchemy 2.1.6, chromadb 1.5.9, torch 2.14.1+cpu, langchain-core 1.6.13, ragas 0.4.3, sentence-transformers 6.2.0, transformers 5.20.2 | `langchain-core` 1.x & `ragas` 0.4.x adalah mayor baru — verifikasi API di dokumentasi resmi saat TASK-03+ / TASK-10 |
| 2026-12-03 | `ragas` 0.4.3 → 0.4.4 | 0.4.3 gagal diimpor dengan langchain-community 0.4.x (`chat_models.vertexai` sudah dihapus); 0.4.4 menghapus impor tersebut |
| 2026-12-03 | Tambah `python-dotenv` eksplisit | Entry point `rag.cli` dan `eval.datasets.*` berjalan di luar `app.core.config.Settings`, sehingga `.env` perlu dimuat manual |
| 2026-10-22 | Frontend terkunci (TASK-00): react 19.3.1, vite 8.3.5, typescript 6.0.3, tailwindcss 4.3.3, react-router 7.18.4 (dipin `^7`; default pnpm sudah v8), vitest 5.0.5, zod 4.6.7, eslint 10 | React Router v7 sesuai spesifikasi |
| 2026-10-22 | shadcn CLI v4 menambah `shadcn` (runtime: `index.css` meng-import `shadcn/tailwind.css`), `radix-ui`, `tw-animate-css`, `@fontsource-variable/geist`, `class-variance-authority`, `clsx`, `tailwind-merge` | Dependensi bawaan shadcn/ui; preset `nova`, base `radix`, warna `neutral` |
| 2026-10-22 | `openapi-typescript` 7.13 hanya mendeklarasikan peer `typescript ^5` | Hanya peringatan peer; `gen:api` tidak terdampak |
| 2026-12-15 | Ganti `llama-cloud-services` → MinerU Cloud API v4 (`httpx` dipindah ke runtime deps); `sqlalchemy>=2` → `sqlalchemy[asyncio]>=2` | `llama-cloud-services` sudah *deprecated* dan korpus awal memang hasil ekstraksi MinerU; memakai MinerU Cloud API v4 via `httpx` menyatukan parser korpus & unggahan PDF tanpa SDK tambahan. Extra `[asyncio]` (`greenlet`) dieksplisitkan karena sebelumnya hanya terbawa transitif oleh `llama-index-core`. |
