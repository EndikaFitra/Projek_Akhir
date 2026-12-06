# Chatbot Peraturan Akademik PENS — RAG + Optimasi Chunking

Proyek Akhir PENS 2026: chatbot berbasis **Retrieval-Augmented Generation (RAG)** untuk
peraturan akademik Politeknik Elektronika Negeri Surabaya. Repositori ini memuat dua
luaran:

1. **Eksperimen** — perbandingan sistematis tiga metode chunking (recursive,
   hierarchical, semantic) pada pipeline RAG yang identik, dievaluasi dengan enam
   metrik RAGAS.
2. **Produk** — aplikasi web FastAPI + React dengan sisi Admin dan sisi Pengguna,
   memakai metode chunking terbaik hasil eksperimen.

Dokumen spesifikasi lengkap ada di [`docs/`](docs/); mulai dari
[`AGENTS.md`](AGENTS.md) untuk peta dokumen.

---

## 1. Arsitektur Singkat

```mermaid
flowchart LR
  subgraph FE["Frontend — React 19 + Vite + Tailwind 4"]
    CHAT[Chat pengguna]
    ADMIN[Dashboard admin]
  end
  subgraph BE["Backend — FastAPI"]
    AUTH[Auth JWT + RBAC]
    ING[Ingestion: upload → LlamaParse → chunk]
    RAG[RAG orchestrator]
    EVAL[Evaluasi online]
  end
  subgraph DATA["Data"]
    PG[(PostgreSQL 16)]
    CH[(ChromaDB — dense bge-m3)]
    BM[(BM25 — sparse)]
  end
  CHAT -->|SSE| RAG
  ADMIN --> ING & EVAL
  ING --> CH & BM & PG
  RAG --> CH & BM & PG
```

- **Ingestion** (admin): PDF/`.md` → LlamaParse (PDF) → normalisasi markdown →
  chunking → embedding `BAAI/bge-m3` → ChromaDB + BM25 + metadata PostgreSQL.
- **Query** (pengguna): dense top-20 + sparse top-20 → Reciprocal Rank Fusion →
  5 chunk → prompt → LLM streaming (SSE) → jawaban + sitasi.
- **Eksperimen**: tiga koleksi Chroma (`chunks_recursive`, `chunks_hierarchical`,
  `chunks_semantic`) dan tiga indeks BM25 dibangun dari korpus yang sama, lalu
  dievaluasi dengan test set dan judge LLM yang sama.

Detail: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## 2. Prasyarat

| Alat | Versi |
|---|---|
| Python | 3.12 (via `uv`) |
| Node.js | 22+ dan `pnpm` |
| Docker + Docker Compose | untuk PostgreSQL & ChromaDB |
| GPU NVIDIA (opsional) | mempercepat embedding; otomatis dipakai bila ada |

`uv` dipakai sebagai package manager backend. Install:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
corepack enable pnpm
```

## 3. Menjalankan Aplikasi (Development)

```bash
# 1. Konfigurasi
cp .env.example .env
#    isi minimal: SECRET_KEY (>= 32 byte), ADMIN_EMAIL, ADMIN_PASSWORD, LLM_API_KEY
#    (LLM_* boleh diarahkan ke endpoint OpenAI-compatible apa pun)

# 2. Infrastruktur
docker compose up -d postgres chroma

# 3. Backend
cd backend
uv sync
uv run alembic upgrade head
uv run fastapi dev app/main.py          # http://localhost:8000, docs di /docs

# 4. Frontend (terminal lain)
cd frontend
pnpm install
pnpm dev                                # http://localhost:5173
```

Login admin memakai `ADMIN_EMAIL` / `ADMIN_PASSWORD` dari `.env` (di-seed saat startup).

### Impor korpus ke database aplikasi

```bash
cd backend
uv run python -m app.scripts.import_corpus --method all
# atau satu metode: --method hierarchical / --limit 5 untuk uji cepat
```

Korpus sumber ada di `data/documents/*.md` (read-only, 303 dokumen).

## 4. Reproduksi Eksperimen

Semua perintah dijalankan dari `backend/`. Prasyarat: PostgreSQL & ChromaDB hidup
(`docker compose up -d postgres chroma`) dan `.env` berisi `LLM_API_KEY` serta
`EMBEDDING_DEVICE=cuda` (atau `cpu`).

```bash
cd backend && uv sync

# 1. Normalisasi korpus → artifacts/corpus/documents.jsonl
uv run python -m rag.cli normalize --source ../data/documents

# 2. Chunking + embedding + indeks untuk ketiga metode
uv run python -m rag.cli index --method all

# 3. (opsional) Uji cepat pipeline dengan satu pertanyaan
uv run python -m rag.cli query "Berapa batas SKS semester 5?"

# 4. Dataset uji: draf → review manual → testset_v1.jsonl
uv run python -m eval.datasets.generate_draft      # draf QA (LLM-assisted)
#    peneliti memvalidasi artifacts/eval/draft/review.csv (kolom validated=true)
uv run python -m eval.datasets.build_testset       # tulis eval/datasets/testset_v1.jsonl

# 5. Run eksperimen (dev lalu test)
uv run python -m eval.run --split dev  --methods recursive,hierarchical,semantic
uv run python -m eval.run --split test --methods recursive,hierarchical,semantic

# 6. Analisis statistik + laporan
uv run python -m eval.stats  --run-dir ../artifacts/experiments/{run_id}
uv run python -m eval.report --run-dir ../artifacts/experiments/{run_id} --out ../docs/results
```

Keluaran run: `artifacts/experiments/{run_id}/` berisi `responses_{method}.jsonl`,
`scores_{method}.csv`, `summary.*`, `judge_cache.jsonl`, dan `run_manifest.json`.
Laporan akhir (tabel + grafik + contoh kegagalan) ditulis ke `docs/results/`.

> **Variabel terkontrol.** Model embedding, LLM generator, parameter retrieval,
> prompt, dan test set identik untuk ketiga metode. Runner menolak run yang
> mengubah salah satunya (lihat `config.json` di direktori run). Perubahan yang
> disengaja dicatat di [`docs/EVALUATION.md`](docs/EVALUATION.md) § 8.

## 5. Deployment Produksi

```bash
cp .env.example .env     # isi SECRET_KEY, ADMIN_*, LLM_API_KEY
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml run --rm corpus   # impor korpus penuh
```

- SPA disajikan nginx di `http://<host>:8080` (ubah `FRONTEND_PORT`).
- Backend hanya di-bind ke loopback; SPA memanggil API lewat proxy nginx.
- Migrasi Alembic dijalankan otomatis oleh entrypoint backend.
- Detail dan batasan: [`docs/progress/TASK-27.md`](docs/progress/TASK-27.md).

## 6. Quality Gate

```bash
# Backend
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy app rag eval
uv run pytest

# Frontend
cd frontend
pnpm lint
pnpm typecheck
pnpm test
```

## 7. Struktur Repositori

```
data/documents/        korpus markdown read-only (303 dokumen)
docs/                  spesifikasi, hasil eksperimen, progress per task
backend/
  app/                 aplikasi FastAPI (api, services, models, workers)
  rag/                 library RAG murni (chunking, embedding, retrieval, generation)
  eval/                dataset, runner, metrik RAGAS, statistik, laporan
frontend/src/          React SPA (chat, admin, auth)
artifacts/             hasil turunan (git-ignored)
docker-compose.yml     stack development (PostgreSQL + ChromaDB)
docker-compose.prod.yml stack produksi (nginx + backend + DB)
```

Peta lengkap: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) § 3.

## 8. Dokumen Penting

| Dokumen | Isi |
|---|---|
| [`docs/PRD.md`](docs/PRD.md) | kebutuhan produk & kriteria sukses |
| [`docs/EVALUATION.md`](docs/EVALUATION.md) | desain eksperimen, metrik, aturan pemilihan metode |
| [`docs/RAG_PIPELINE.md`](docs/RAG_PIPELINE.md) | spesifikasi chunking, embedding, retrieval, prompt |
| [`docs/DATABASE_SCHEMA.md`](docs/DATABASE_SCHEMA.md) | skema PostgreSQL & koleksi Chroma |
| [`docs/API_SPEC.md`](docs/API_SPEC.md) | kontrak REST API |
| [`docs/TASKS.md`](docs/TASKS.md) | backlog & status tiap task |
| [`docs/results/`](docs/results/) | tabel & grafik hasil eksperimen |
