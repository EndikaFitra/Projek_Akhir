# AGENTS.md — Panduan Utama untuk Coding Agent

> Baca file ini **pertama kali** sebelum mengerjakan apa pun. Semua dokumen spesifikasi ada di `docs/`.

## 1. Ringkasan Proyek

**Judul:** Pengembangan Chatbot Peraturan Akademik Perguruan Tinggi Berbasis Retrieval-Augmented Generation (RAG) dengan Optimasi Metode Chunking untuk Peningkatan Performa Retrieval dan Generasi Jawaban (Proyek Akhir PENS, 2026).

Dua luaran wajib:
1. **Eksperimen** — perbandingan sistematis 3 metode chunking (Recursive, Hierarchical, Semantic) pada pipeline RAG yang identik, dievaluasi dengan 6 metrik RAGAS.
2. **Produk** — chatbot web (FastAPI + React) dengan sisi Admin dan sisi Pengguna, memakai metode chunking terbaik hasil eksperimen.

## 2. Peta Dokumen

| File | Isi | Kapan dibaca |
|---|---|---|
| [docs/PRD.md](docs/PRD.md) | Kebutuhan produk, aktor, fitur, NFR, kriteria sukses | Selalu |
| [docs/TECH_STACK.md](docs/TECH_STACK.md) | Pilihan teknologi + alasan + versi | Saat setup / menambah dependency |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Arsitektur 3 lapis, struktur repo, alur data | Sebelum membuat modul baru |
| [docs/DATA_CORPUS.md](docs/DATA_CORPUS.md) | Karakteristik korpus `data/documents/*.md` & normalisasi | Sebelum menyentuh ingestion/chunking |
| [docs/RAG_PIPELINE.md](docs/RAG_PIPELINE.md) | Spesifikasi chunking, embedding, hybrid retrieval, prompt | Saat mengerjakan pipeline RAG |
| [docs/EVALUATION.md](docs/EVALUATION.md) | Desain eksperimen, dataset uji, RAGAS, pemilihan metode | Saat mengerjakan evaluasi |
| [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) | Skema PostgreSQL + koleksi ChromaDB | Saat membuat model/migrasi |
| [docs/API_SPEC.md](docs/API_SPEC.md) | Kontrak REST API | Saat backend/frontend |
| [docs/FRONTEND_SPEC.md](docs/FRONTEND_SPEC.md) | Halaman, komponen, alur UI | Saat frontend |
| [docs/TASKS.md](docs/TASKS.md) | **Backlog berurutan + acceptance criteria** | Selalu — ambil task dari sini |
| [docs/CONVENTIONS.md](docs/CONVENTIONS.md) | Coding standard, testing, git, Definition of Done | Selalu |

## 3. Aturan Kerja Agent

1. **Kerjakan task dari [docs/TASKS.md](docs/TASKS.md) secara berurutan** sesuai dependensi. Jangan lompat fase tanpa alasan.
2. Setelah task selesai: centang checkbox di `TASKS.md`, tulis ringkasan singkat di `docs/progress/TASK-XX.md` (apa yang dibuat, cara menjalankan, keterbatasan).
3. **Sumber kebenaran data:** `data/documents/*.md` (303 file markdown hasil parsing PDF dari pens.ac.id) dan `data/manifest.json` (metadata sumber/URL). **Read-only — jangan ubah file di `data/documents/`.** Hasil turunan ditulis ke `artifacts/`.
4. **Artefak lama di `data/`** (`app.db`, `canonical/`, `chunks/`, `api/`, `corpus_*`, `source_review/`, `documents_extracted/`) berasal dari percobaan sebelumnya (SQLite + stdlib, semantic chunking berbasis TF-IDF). Boleh dibaca sebagai referensi, **jangan dijadikan dependensi** pipeline baru.
5. **Variabel terkontrol eksperimen tidak boleh diubah diam-diam**: model embedding, LLM generator, parameter retrieval, prompt, dan dataset uji harus sama untuk ketiga metode chunking. Perubahan wajib dicatat di `docs/EVALUATION.md` § Changelog.
6. Semua konfigurasi (API key, URL DB, nama model) lewat environment variable / `.env` — **jangan hardcode secret**.
7. Jangan menambah dependency di luar [docs/TECH_STACK.md](docs/TECH_STACK.md) tanpa mencatat alasannya di file tersebut.
8. Jika spesifikasi ambigu/kontradiktif, pilih opsi paling sederhana yang memenuhi PRD, lalu catat di bagian **Keputusan Terbuka** di `docs/PRD.md`.

## 4. Perintah Cepat (target setelah TASK-00)

```bash
# Infrastruktur (PostgreSQL + ChromaDB)
docker compose up -d postgres chroma

# Backend
cd backend && uv sync && uv run alembic upgrade head && uv run fastapi dev app/main.py

# Frontend
cd frontend && pnpm install && pnpm dev

# Pipeline eksperimen
cd backend && uv run python -m rag.cli ingest --source ../data/documents
uv run python -m rag.cli index --method all
uv run python -m eval.run --methods recursive,hierarchical,semantic

# Quality gate
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app rag eval && uv run pytest
cd frontend && pnpm lint && pnpm typecheck && pnpm test
```

## 5. Bahasa

- Kode, nama variabel, commit message: **Inggris**.
- Prompt LLM, teks UI, dan jawaban chatbot: **Bahasa Indonesia**.
- Dokumentasi di `docs/`: Bahasa Indonesia.
