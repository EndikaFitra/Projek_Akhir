# TASK-05 · Embedding & Semantic chunker

**Status:** kode selesai, run korpus semantic **tertunda** (model bge-m3 belum terunduh) · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-11-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `rag/embedding/embedder.py` | `Embedder` membungkus `SentenceTransformer` (bge-m3). Encode dilakukan per batch dan dinormalisasi (`normalize_embeddings=True`). Model di-lazy-load, dan `get_embedder()` adalah singleton per `(model, device, batch_size)` (`lru_cache`). Antarmukanya `embed_documents`/`embed_query`, kompatibel dengan LangChain `Embeddings` |
| `rag/chunking/sentences.py` | Sentence splitter Indonesia. Tidak memotong di singkatan (`dll.`, `dsb.`, `No.`, `Rp.`, dll.), penanda ayat/butir (`(2)`, `a.`, `1.`), `Pasal 5 ayat (2)`, angka desimal, atau heading markdown. Mengembalikan span offset karakter ke sumber |
| `rag/chunking/semantic.py` | `SemanticChunker` sesuai RAG_PIPELINE § 2.3. Kalimat digabung dengan tetangganya (`buffer_size=1`), di-embed, lalu dipotong pada jarak kosinus di atas persentil 95, memakai fungsi threshold dari `langchain_experimental.SemanticChunker`. Post-processing: grup > 512 token dipecah recursive, grup < 32 token digabung ke tetangga, hierarki BAB/Pasal/ayat diambil dari `HeadingMap`, dan `start`/`end` dicatat |
| `rag/config.py` | `embedding_model` (`$EMBEDDING_MODEL`, default `BAAI/bge-m3`), `embedding_device` (`$EMBEDDING_DEVICE`, default `cpu`), `embedding_batch_size=32`, `semantic_breakpoint_type="percentile"`, `semantic_breakpoint_amount=95`, `semantic_buffer_size=1` |
| `rag/chunking/pipeline.py` + `rag/cli.py` | `uv run python -m rag.cli chunk --method {recursive,hierarchical,semantic,all}` membaca `artifacts/corpus/documents.jsonl` dan melewati duplikat. Hasilnya ditulis ke `artifacts/chunks/{method}.jsonl` secara atomik (lewat `.tmp`), dan statistik per metode di-*merge* ke `artifacts/chunks/manifest.json` (n_chunks, token mean/median/p95/min/max, below_min, sha256, corpus_digest) |
| `rag/chunking/registry.py` | `semantic` terdaftar |
| Test | `test_embedding.py` (singleton, batch, normalisasi; model di-mock), `test_sentences.py` (AC: `Pasal 5 ayat (2)` dan `dll.` tidak terpotong, ditambah singkatan lain, enumerasi, offset), `test_chunking_semantic.py` (embedding palsu: breakpoint, ≤ 512 token, cakupan penuh, metadata), `test_chunking_pipeline.py` (CLI, manifest merge, skip duplikat). `integration/test_semantic_real.py` bertanda `slow` dan memerlukan bge-m3 |

## Hasil

- Quality gate: ruff + format lulus, mypy bersih (50 file), pytest **246 passed** (2 `slow` di-deselect).
- `rag.cli chunk` pada 263 dokumen non-duplikat:

| Metode | Chunk | Mean | Median | p95 | Max | < 32 token | Gagal |
|---|---|---|---|---|---|---|---|
| recursive | 3031 | 418.0 | 470 | 511 | 512 | 0 | 0 |
| hierarchical | 4823 | 292.1 | 276 | 503 | 510 | 18 | 0 |
| semantic | — | — | — | — | — | — | belum dijalankan |

## Keterbatasan / Pekerjaan tertunda

- **AC "ketiga metode berjalan pada seluruh korpus" belum terpenuhi untuk semantic.** Unduhan bge-m3 (±2,3 GB, tanpa `HF_TOKEN`) macet di ±268 MB, lalu dihentikan atas keputusan pengguna. Setelah model tersedia, jalankan:
  ```bash
  cd backend
  uv run python -m rag.cli chunk --method semantic
  uv run pytest -m slow tests/integration/test_semantic_real.py
  ```
  Kemudian isi baris semantic pada tabel di atas. Tip: set `HF_TOKEN`, atau unduh lebih dulu dengan `huggingface-cli download BAAI/bge-m3`. Pada CPU dengan RAM tersedia ±3 GB, proses ini mungkin lambat. Pertimbangkan `EMBEDDING_DEVICE=cuda` (RTX 3050 6 GB).
- Sentence splitter memiliki beberapa penyimpangan kecil dari daftar di spesifikasi:
  - Singkatan `rp` ditambahkan.
  - Penanda enumerasi angka dibatasi maksimal 3 digit.
  - Kalimat yang diakhiri singkatan atau angka berpoin (misalnya "… Ibu." atau "… 5.") tidak dipecah. Ini *trade-off* agar tidak salah potong.
- Chunk semantic yang hanya berisi heading bisa tetap < 32 token bila tidak ada tetangga yang bisa digabung.
- **2026-12-03 — perbaikan OOM:** run semantic pertama terbunuh OOM saat memproses `5-tata-cara-penanganan-pelanggaran-etik-5-fix` (satu "kalimat" 8.039 token memberi padding batch 32 → RSS 5,5 GB). `Embedder` sekarang membatasi `max_seq_length` model ke 1.024 token dan memecah batch berdasarkan anggaran karakter (16.000) sehingga teks sangat panjang tidak lagi di-pad dengan puluhan kalimat pendek. Dokumen penyebab kini selesai dengan puncak RSS 2,35 GB (123 chunk, maks 512 token). Model dan vektor tidak berubah untuk chunk normal (< 512 token).
