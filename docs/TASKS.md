# Backlog Task

Kerjakan berurutan. Kolom **Dep** = task yang harus selesai dulu. Setelah selesai: centang `[x]`, tulis `docs/progress/TASK-XX.md`.

> Catatan: laporan `TASK-0X-REPORT.md` di `data/` berasal dari iterasi sebelumnya dan **tidak** terkait penomoran di file ini.

## Ringkasan Fase

| Fase | Task | Luaran |
|---|---|---|
| 0. Fondasi | 00–01 | Repo, tooling, infra Docker |
| 1. Korpus | 02 | Korpus ternormalisasi |
| 2. Pipeline RAG | 03–08 | 3 chunker, indeks hybrid, generasi bersitasi |
| 3. Eksperimen | 09–12 | Dataset uji, runner RAGAS, analisis, metode terbaik |
| 4. Backend | 13–19 | API auth, dokumen, pengguna, chat, admin |
| 5. Frontend | 20–25 | Admin Dashboard & Chat UI |
| 6. Finalisasi | 26–28 | E2E, deployment, dokumentasi |

> Fase 4–5 dapat dikerjakan paralel dengan Fase 3 setelah TASK-08 selesai.

---

## Fase 0 — Fondasi

### [x] TASK-00 · Scaffolding repository
**Dep:** –
- Buat struktur folder sesuai [ARCHITECTURE.md](ARCHITECTURE.md) § 3.
- `backend/`: `uv init`, Python 3.12, `pyproject.toml` dengan dependency [TECH_STACK.md](TECH_STACK.md) (grup `dev`, `eval`), konfigurasi ruff/mypy/pytest.
- `frontend/`: Vite React-TS, Tailwind v4, shadcn/ui init, ESLint, Prettier, vitest; script `lint`, `typecheck`, `test`, `gen:api`.
- `.env.example`, update `.gitignore` (`artifacts/`, `.env`, `node_modules/`, `data/venv/`, `*.db`, `hf_cache/`).
- **AC:** `uv run pytest` & `pnpm test` jalan (0 test pun lulus); quality gate lulus pada repo kosong.

### [x] TASK-01 · Infrastruktur Docker & koneksi
**Dep:** 00
- `docker-compose.yml`: `postgres`, `chroma`, `backend`, `frontend` + volume ([TECH_STACK.md](TECH_STACK.md) § 4).
- `app/core/config.py` (pydantic-settings), `app/db/session.py` (async engine), Alembic init (async), Chroma client factory.
- Endpoint `GET /api/v1/health` memeriksa DB & Chroma.
- **AC:** `docker compose up -d postgres chroma` + `fastapi dev` → `/health` mengembalikan `db: ok, chroma: ok`.

---

## Fase 1 — Korpus

### [x] TASK-02 · Normalisasi korpus
**Dep:** 00
- `rag/corpus/`: loader `data/documents/*.md`, join metadata `data/manifest.json` (stem nama file) & kategori `data/documents_by_type/`.
- Implementasi normalisasi sesuai [DATA_CORPUS.md](DATA_CORPUS.md) § 3 (bersihkan, tabel → teks, rekonstruksi heading BAB/Bagian/Paragraf/Pasal, deteksi duplikat).
- CLI `rag.cli normalize` → `artifacts/corpus/documents.jsonl` + `report.md` + `corpus_digest`.
- **AC:**
  - 303 dokumen terbaca, 0 crash; duplikat ditandai.
  - Pada `peraturan-akademik-2024`: semua `Pasal 1…N` terdeteksi berurutan tanpa loncatan; heading `Pasal 7` (level `#` di sumber) ternormalisasi ke `####`.
  - `## Pasal 2` + `## Penyelenggaraan Program Pendidikan` → `#### Pasal 2 Penyelenggaraan Program Pendidikan`.
  - Unit test dengan fixture potongan nyata dari 3 dokumen (2018, 2024, statuta).

---

## Fase 2 — Pipeline RAG

### [x] TASK-03 · Kontrak chunking & Recursive chunker
**Dep:** 02
- `rag/chunking/base.py` (`Chunk`, `Chunker` Protocol, util token `tiktoken`, `chunk_id` deterministik, enrich metadata hierarki berbasis offset), `registry.py`.
- `recursive.py` sesuai [RAG_PIPELINE.md](RAG_PIPELINE.md) § 2.1.
- **AC:** test — semua chunk ≤ 512 token; konkatenasi tanpa overlap mencakup seluruh teks; metadata `pasal` terisi untuk chunk di dalam Pasal.

### [x] TASK-04 · Hierarchical chunker + LlamaParse
**Dep:** 03
- `hierarchical.py` sesuai § 2.2 (split header, sub-split > 512, merge < 32, contextual header, ekstraksi ayat).
- `rag/parsing/llamaparse.py`: PDF → markdown (async, timeout, retry); hasil masuk normalisasi yang sama.
- **AC:** pada `peraturan-akademik-2024` tidak ada chunk yang berisi dua Pasal berbeda; setiap chunk punya `heading_path`; test LlamaParse di-mock; 1 test `slow` dengan PDF nyata dari `data/documents_by_type/`.

### [x] TASK-05 · Embedding & Semantic chunker
> Run semantic penuh selesai di GPU (3804 chunk, 687,7 s) — lihat `docs/progress/TASK-05.md`.
**Dep:** 03
- `rag/embedding/embedder.py` (bge-m3, singleton, batch, normalize).
- `semantic.py` sesuai § 2.3 (SemanticChunker + sentence splitter Indonesia + post-processing).
- CLI `rag.cli chunk --method all` → `artifacts/chunks/{method}.jsonl` + `manifest.json` (statistik per metode).
- **AC:** ketiga metode berjalan pada seluruh korpus; statistik tercatat; sentence splitter tidak memotong `Pasal 5 ayat (2)` atau `dll.` (unit test).

### [x] TASK-06 · Indexing dense (Chroma) & sparse (BM25)
> Indeks penuh terisi (3031/4823/3804) dan re-index idempoten — lihat `docs/progress/TASK-06.md`.
**Dep:** 05, 01
- `rag/stores/chroma_store.py` (upsert batch, delete by doc, query dengan filter `is_active`).
- `rag/stores/bm25_store.py` + tokenizer Indonesia + stopwords; save/load pkl; rebuild.
- CLI `rag.cli index --method all`.
- **AC:** 3 koleksi Chroma terisi sejumlah chunk di manifest; BM25 pkl per metode; re-index idempoten (jumlah tidak berlipat).

### [x] TASK-07 · Hybrid retrieval + RRF
> AC p95 latensi terukur pada korpus penuh: 54 ms — lihat `docs/progress/TASK-07.md`.
**Dep:** 06
- `rag/retrieval/{dense,sparse,rrf,hybrid}.py`; dense & sparse paralel; mode `hybrid|dense|sparse` (untuk ablation).
- **AC:** unit test RRF; kueri "Pasal 12" memunculkan chunk Pasal 12 di top-5 via BM25; p95 latensi retrieval ≤ 500 ms pada korpus penuh (catat angka).

### [x] TASK-08 · Generasi, prompt, sitasi, `RAGPipeline`
> Demo 5 pertanyaan nyata selesai, termasuk penolakan baku — lihat `docs/progress/TASK-08.md`.
**Dep:** 07
- `rag/generation/{prompts,llm,citation,rewriter}.py`, `rag/pipeline.py` (`answer()` & `astream()`), `RAGResult`.
- CLI `rag.cli query`.
- **AC:** jawaban bersitasi `[n]` ter-map ke chunk; pertanyaan di luar korpus ("Siapa presiden Prancis?") menghasilkan kalimat penolakan baku; test dengan LLM mock; demo 5 pertanyaan nyata dicatat di progress.

---

## Fase 3 — Eksperimen

### [x] TASK-09 · Dataset uji
**Dep:** 02
- `eval/datasets/generate_draft.py`: draf QA (LLM-assisted) dari dokumen regulasi sesuai proporsi tipe di [EVALUATION.md](EVALUATION.md) § 3.
- Template review CSV → peneliti memvalidasi → `testset_v1.jsonl` (`validated=true` saja), split dev/test.
- **AC:** ≥ 60 (target 100) item tervalidasi, skema valid (pydantic), proporsi tipe dilaporkan. **Butuh validasi manusia — agent menyiapkan draf & tooling, lalu berhenti dan minta peneliti mereview.**

### [x] TASK-10 · Runner eksperimen & metrik RAGAS
**Dep:** 08, 09
- `eval/run.py`: validasi variabel terkontrol, generate respons per metode, hitung 6 metrik RAGAS, metrik tambahan (Hit@5, MRR, latensi), cache judge, `run_manifest.json`.
- **AC:** run pada dev set berhasil untuk 3 metode; output lengkap di `artifacts/experiments/{run_id}/`; run dapat di-resume tanpa memanggil ulang LLM untuk item yang sudah ada.

### [x] TASK-11 · Tuning (opsional) pada dev set
> Dilewati secara sadar: parameter default dibekukan dan identik untuk ketiga metode — lihat [EVALUATION.md](EVALUATION.md) § 8 Changelog 2026-12-06.
**Dep:** 10
- Grid kecil & anggaran sama per metode (mis. chunk_size {256, 512}, overlap {0, 64}, semantic percentile {90, 95}). Pilih konfigurasi terbaik per metode berdasarkan skor gabungan dev.
- **AC:** tabel tuning tersimpan; konfigurasi final dibekukan dan dicatat di Changelog [EVALUATION.md](EVALUATION.md).

### [x] TASK-12 · Run final, analisis statistik, pemilihan metode
> Run `test-2026-12-09`: 75 item × 3 metode, `gagal_*=0`; metode terbaik `hierarchical` (faithfulness 0,859 vs baseline 0,69, tie-break § 6). Satu seed karena anggaran waktu — lihat `docs/progress/TASK-12.md`.
**Dep:** 10 (11 jika dikerjakan)
- Run test set (3× seed bila anggaran cukup); `eval/stats.py` (Friedman + Wilcoxon-Holm); `eval/report.py` (tabel markdown/CSV, grafik bar/radar/boxplot, rincian per tipe, contoh kegagalan).
- **AC:** `summary.md` berisi tabel 3×6 + p-value + metode terbaik sesuai aturan § 6; `ACTIVE_CHUNKING_METHOD` diperbarui; perbandingan dengan baseline faithfulness 0,69.

---

## Fase 4 — Backend Aplikasi

### [x] TASK-13 · Model DB & migrasi
> Catatan: 11 tabel + 7 enum; `alembic upgrade head` / `downgrade base` dan `alembic check` terverifikasi — lihat `docs/progress/TASK-13.md`.
**Dep:** 01
- ORM + Alembic migration untuk semua tabel di [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).
- **AC:** `alembic upgrade head` & `downgrade base` sukses di PostgreSQL; test migrasi.

### [x] TASK-14 · Autentikasi & RBAC
> Catatan: JWT + rotasi refresh + rate limit + RBAC teruji pada PostgreSQL; seed admin idempoten — lihat `docs/progress/TASK-14.md`.
**Dep:** 13
- Login/refresh (rotasi)/logout/me/ubah password; Argon2; JWT; dependency `get_current_user`, `require_role("admin")`; rate limit login; seed admin dari env.
- **AC:** test: login sukses/gagal, token kedaluwarsa → 401, user → `/admin/*` = 403, refresh token lama setelah rotasi ditolak.

### [x] TASK-15 · Manajemen pengguna (admin)
> Catatan: CRUD + filter + paginasi + guard self-service teruji pada PostgreSQL — lihat `docs/progress/TASK-15.md`.
**Dep:** 14
- Endpoint [API_SPEC.md](API_SPEC.md) § 5.
- **AC:** CRUD + filter + paginasi teruji; admin tidak dapat menonaktifkan/menurunkan dirinya sendiri; email duplikat → 409.

### [x] TASK-16 · Manajemen dokumen & ingestion job
> Catatan: unggah/ganti/hapus/reindex/nonaktif + job progres + impor korpus teruji; Chroma & BM25 ikut berubah — lihat `docs/progress/TASK-16.md`.
**Dep:** 14, 06
- Upload (validasi MIME/ukuran/sha256), simpan file, buat `ingestion_jobs`, background worker: parse (LlamaParse jika PDF) → normalisasi → chunk → embed → Chroma → tabel `chunks` → rebuild BM25 → `ready`.
- Update/ganti file/hapus/aktif-nonaktif/reindex/pratinjau chunk; status job.
- CLI `python -m app.scripts.import_corpus` untuk impor massal 303 dokumen korpus ke DB + indeks (FR-DOC-7).
- **AC:** unggah PDF uji → status berpindah hingga `ready`; hapus dokumen menghilangkan chunk dari Chroma & BM25; dokumen nonaktif tidak muncul di retrieval; error parsing → `failed` + pesan.

### [x] TASK-17 · Chat API + SSE
> Catatan: sesi, SSE `start/token/citations/done/error`, riwayat multi-turn, `message_contexts`, judul otomatis, feedback, rate limit 20/menit — lihat `docs/progress/TASK-17.md`.
**Dep:** 14, 08
- Sesi CRUD, kirim pesan → SSE (`start/token/citations/done/error`), query rewriting multi-turn, simpan messages + `message_contexts`, judul otomatis, feedback.
- **AC:** test SSE dengan pipeline mock; user tidak dapat membaca sesi user lain (403/404); pesan error tersimpan dengan `status=error`; rate limit aktif.

### [x] TASK-18 · Admin monitoring & evaluasi API
> Catatan: stats, log percakapan + detail konteks, import summary eksperimen, evaluasi online (RAGAS, runner injectable), dan settings metode aktif — lihat `docs/progress/TASK-18.md`.
**Dep:** 17, 10
- `/admin/stats`, `/admin/conversations`, `/admin/evaluations` (+ import hasil eksperimen, evaluasi online background), `/admin/settings`.
- **AC:** stats akurat terhadap data seed; import `summary` run eksperimen tampil di endpoint; evaluasi online menulis `evaluation_results`.

### [x] TASK-19 · Hardening backend
> Catatan: handler error seragam, CORS whitelist, request-id middleware + structlog JSON, timeout/retry LLM, ekspor `docs/openapi.json`, coverage `rag/` 96% — lihat `docs/progress/TASK-19.md`.
**Dep:** 15–18
- Exception handler seragam, CORS whitelist, request-id middleware, structlog JSON, timeout & retry LLM, ekspor `openapi.json`.
- **AC:** semua error mengikuti format `{error:{code,message}}`; log memuat `request_id`; coverage `rag/` ≥ 70%.

---

## Fase 5 — Frontend

### [x] TASK-20 · Fondasi frontend
> Catatan: API client + tipe OpenAPI, refresh interceptor, auth provider/guard, layout admin & chat, login, toast, 404, test login/guard — lihat `docs/progress/TASK-20.md`.
**Dep:** 00, 19 (bisa mulai dengan mock msw)
- API client + generate tipe dari OpenAPI, React Query provider, router & guard, `AdminLayout` (sidebar) & `ChatLayout`, halaman Login, refresh token interceptor, toast, 404.
- **AC:** login admin → `/admin`, user → `/chat`; akses rute admin oleh user → redirect; test login flow.

### [x] TASK-21 · User Chat Interface
**Dep:** 20, 17
- Sesuai [FRONTEND_SPEC.md](FRONTEND_SPEC.md) § 3: sidebar sesi, chat bubble, `useChatStream` (SSE + abort), markdown, badge & panel sitasi + dialog, feedback, empty state, responsif.
- **AC:** streaming tampil token demi token; klik sitasi menampilkan teks sumber; riwayat sesi dapat dibuka/diganti nama/dihapus; test render sitasi.

### [x] TASK-22 · Admin — Manajemen Dokumen
**Dep:** 20, 16
- Tabel + filter + dialog unggah (pilih metode chunking) + polling status + aksi + halaman detail/pratinjau chunk.
- **AC:** alur unggah → `ready` terlihat di UI tanpa reload; hapus dengan konfirmasi.

### [x] TASK-23 · Admin — Manajemen Pengguna
**Dep:** 20, 15
- **AC:** CRUD + reset password + validasi zod berfungsi.

### [x] TASK-24 · Admin — Dashboard, Log Percakapan
**Dep:** 20, 18
- **AC:** kartu statistik & grafik tampil; drawer detail percakapan menampilkan konteks + skor dense/BM25/RRF.

### [x] TASK-25 · Admin — Halaman Evaluasi
**Dep:** 20, 18, 12
- Tabel 3×6 dengan sorotan, bar & radar chart, trigger evaluasi online, pengaturan metode aktif.
- **AC:** data run eksperimen final tampil sama dengan `summary.md`.

---

## Fase 6 — Finalisasi

### [x] TASK-26 · Pengujian end-to-end & UAT
> Skenario E2E manual lulus (unggah → tanya → sitasi → log → feedback); Playwright & UAT opsional tidak dipakai — lihat `docs/progress/TASK-26.md`.
**Dep:** 21–25
- Playwright (opsional, catat di TECH_STACK) atau skenario manual terdokumentasi: admin unggah PDF → user bertanya → jawaban bersitasi → log & feedback tercatat.
- Kuesioner UAT singkat (opsional, skala Likert/SUS) untuk mahasiswa.
- **AC:** skenario lulus; hasil dicatat di `docs/progress/TASK-26.md`.

### [x] TASK-27 · Deployment
**Dep:** 26
- Dockerfile produksi (backend multi-stage, frontend build → nginx), `docker compose -f docker-compose.prod.yml up`, healthcheck, seed admin, impor korpus.
- **AC:** stack berjalan dari clean clone dengan `.env` saja.

### [x] TASK-28 · Dokumentasi akhir
> README final (setup, arsitektur, reproduksi, hasil run final), `docs/results/`, `docs/screenshots/` + `scripts/screenshots.py` — lihat `docs/progress/TASK-28.md`.
**Dep:** 27
- `README.md` root (setup, arsitektur, cara reproduksi eksperimen), screenshot UI untuk buku PA, ekspor tabel/grafik eksperimen ke `docs/results/`.
- **AC:** pihak lain dapat mereproduksi eksperimen & menjalankan aplikasi hanya dengan README.
