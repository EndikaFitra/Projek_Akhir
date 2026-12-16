# Arsitektur Sistem

## 1. Arsitektur 3 Lapis (Proposal Gambar 3.2)

```mermaid
flowchart TB
  subgraph Presentation["Presentation Layer — React + TS + Tailwind"]
    AD[Admin Dashboard]
    UC[User Chat Interface]
  end
  subgraph Application["Application Layer — FastAPI"]
    AUTH[Auth: JWT + RBAC]
    DOC[Document Management]
    USR[User Management]
    ORC[RAG Orchestrator]
    EVAL[Evaluation Module]
  end
  subgraph Data["Data Layer"]
    PG[(PostgreSQL)]
    CH[(ChromaDB — dense)]
    BM[(BM25 index — sparse)]
  end
  EXT1[[MinerU Cloud API]]
  EXT2[[LLM API]]

  AD -- REST --> AUTH & DOC & USR & EVAL
  UC -- REST/SSE --> AUTH & ORC
  DOC --> EXT1
  DOC --> CH & BM & PG
  ORC --> CH & BM & PG
  ORC --> EXT2
  EVAL --> PG & EXT2
```

## 2. Alur Data

### 2.1 Ingestion (sisi Admin, Proposal Gambar 3.1)

```
PDF upload ─► MinerU Cloud API ─► Markdown ─┐
MD (korpus awal) ─────────────────────┴─► Normalisasi heading ─► Chunking (recursive|hierarchical|semantic)
        ├─► Embedding (bge-m3) ─► ChromaDB collection  chunks_{method}
        ├─► BM25 indexing     ─► artifacts/bm25/{method}.pkl
        └─► Metadata dokumen & chunk ─► PostgreSQL
```

### 2.2 Query (sisi User)

```
Pertanyaan ─► (query rewriting bila multi-turn)
   ├─► Query embedding ─► ChromaDB  ─► Top-K dense (20)
   └─► Tokenisasi       ─► BM25     ─► Top-K sparse (20)
          └─► Reciprocal Rank Fusion ─► Final K (5) ─► Prompt construction ─► LLM (stream)
                 ─► Jawaban + sitasi ─► SSE ke client ─► simpan message + retrieval log ke PostgreSQL
```

## 3. Struktur Repository (target)

```
PROJEK_AKHIR/
├── AGENTS.md / CLAUDE.md
├── docs/                      # spesifikasi (file ini) + docs/progress/TASK-XX.md
├── data/                      # READ-ONLY: korpus .md, manifest.json, artefak lama
├── artifacts/                 # git-ignored: hasil turunan
│   ├── corpus/                # dokumen ternormalisasi (jsonl)
│   ├── chunks/{method}.jsonl
│   ├── bm25/{method}.pkl
│   └── experiments/{run_id}/  # respons mentah, skor, grafik, manifest
├── backend/
│   ├── pyproject.toml / uv.lock / Dockerfile / alembic.ini
│   ├── alembic/versions/
│   ├── app/                   # aplikasi web FastAPI
│   │   ├── main.py            # app factory, middleware, router
│   │   ├── core/              # config.py, security.py, logging.py, deps.py
│   │   ├── db/                # session.py, base.py
│   │   ├── models/            # SQLAlchemy ORM
│   │   ├── schemas/           # Pydantic DTO
│   │   ├── repositories/      # akses DB
│   │   ├── services/          # logika bisnis (auth, documents, chat, users, eval)
│   │   ├── api/v1/            # routers: auth, users, documents, chat, admin
│   │   └── workers/           # background ingestion job
│   ├── rag/                   # library RAG murni — TIDAK boleh import dari app/
│   │   ├── config.py          # RAGConfig (pydantic) — single source parameter
│   │   ├── corpus/            # loader, normalizer, metadata (manifest.json)
│   │   ├── parsing/           # mineru client (Cloud API v4)
│   │   ├── chunking/          # base.py, recursive.py, hierarchical.py, semantic.py, registry.py
│   │   ├── embedding/         # embedder.py (singleton, batch)
│   │   ├── stores/            # chroma_store.py, bm25_store.py
│   │   ├── retrieval/         # dense.py, sparse.py, rrf.py, hybrid.py
│   │   ├── generation/        # prompts.py, llm.py, citation.py, rewriter.py
│   │   ├── pipeline.py        # RAGPipeline.answer() / .astream()
│   │   └── cli.py             # ingest | index | query
│   ├── eval/                  # eksperimen: dataset, runner, ragas_metrics, stats, report
│   └── tests/                 # unit/, integration/, fixtures/
├── frontend/
│   ├── package.json / vite.config.ts / Dockerfile
│   └── src/
│       ├── api/               # client.ts, generated types, hooks per resource
│       ├── features/          # auth/, chat/, admin-documents/, admin-users/, admin-eval/, dashboard/
│       ├── components/ui/     # shadcn
│       ├── layouts/           # AdminLayout (sidebar), ChatLayout
│       ├── routes.tsx
│       └── lib/
├── docker-compose.yml
└── .env.example
```

**Aturan dependensi:** `app/ → rag/` boleh; `rag/ → app/` dilarang. `eval/ → rag/` boleh. Dengan begitu eksperimen dan produk memakai kode pipeline yang **sama persis**.

## 4. Keputusan Arsitektur (ADR singkat)

| # | Keputusan | Alasan |
|---|---|---|
| A1 | Satu koleksi ChromaDB per metode chunking (`chunks_recursive`, `chunks_hierarchical`, `chunks_semantic`) | Isolasi eksperimen; produksi cukup memakai koleksi aktif (`ACTIVE_CHUNKING_METHOD`) |
| A2 | BM25 disimpan sebagai pickle per metode, di-rebuild setiap dokumen berubah | `rank-bm25` tidak mendukung update inkremental; rebuild ± 20 rb chunk hanya hitungan detik |
| A3 | Embedding dihitung di backend (bukan embedding function Chroma) | Kontrol penuh atas model, prefix, batch; vektor dikirim eksplisit ke Chroma |
| A4 | `chunk_id` deterministik = `sha1(doc_id + method + index + text)` | Idempotent re-index, dedup, dan pencocokan ground-truth context |
| A5 | Streaming via SSE, bukan WebSocket | Satu arah, sederhana, kompatibel proxy |
| A6 | Background job sederhana (BackgroundTasks + tabel `ingestion_jobs`) | Cukup untuk skala PA; status persisten di DB |
| A7 | Metadata hierarki disimpan pada setiap chunk (`bab`, `pasal`, `ayat`, `heading_path`) untuk **semua** metode | Sitasi seragam & perbandingan adil |
