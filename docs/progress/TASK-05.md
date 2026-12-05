# TASK-05 · Embedding & Semantic chunker

**Status:** selesai — ketiga metode berjalan pada seluruh korpus (semantic di GPU) · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-05

## Ringkasan

| Komponen | Isi |
|---|---|
| `rag/embedding/embedder.py` | `Embedder` membungkus `SentenceTransformer` (bge-m3). Encode dilakukan per batch dan dinormalisasi (`normalize_embeddings=True`). Model di-lazy-load, dan `get_embedder()` adalah singleton per `(model, device, batch_size)` (`lru_cache`). Antarmukanya `embed_documents`/`embed_query`, kompatibel dengan LangChain `Embeddings` |
| `rag/chunking/sentences.py` | Sentence splitter Indonesia. Tidak memotong di singkatan (`dll.`, `dsb.`, `No.`, `Rp.`, dll.), penanda ayat/butir (`(2)`, `a.`, `1.`), `Pasal 5 ayat (2)`, angka desimal, atau heading markdown. Mengembalikan span offset karakter ke sumber |
| `rag/chunking/semantic.py` | `SemanticChunker` sesuai RAG_PIPELINE § 2.3. Kalimat digabung dengan tetangganya (`buffer_size=1`), di-embed, lalu dipotong pada jarak kosinus di atas persentil 95, memakai fungsi threshold dari `langchain_experimental.SemanticChunker`. Post-processing: grup > 512 token dipecah recursive, grup < 32 token digabung ke tetangga, hierarki BAB/Pasal/ayat diambil dari `HeadingMap`, dan `start`/`end` dicatat |
| `rag/config.py` | `embedding_model` (`$EMBEDDING_MODEL`, default `BAAI/bge-m3`), `embedding_device` (`$EMBEDDING_DEVICE`, default `cuda` bila tersedia, jika tidak `cpu`), `embedding_batch_size=32`, `semantic_breakpoint_type="percentile"`, `semantic_breakpoint_amount=95`, `semantic_buffer_size=1` |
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
| semantic | 3804 | 326.6 | 379 | 510 | 512 | 6 | 0 |

## Keterbatasan / Pekerjaan tertunda

- **AC terpenuhi.** Run semantic penuh selesai pada 2026-12-05 di GPU (RTX 3050 6 GB): 263 dokumen, 3.804 chunk, 687,7 s. Lihat § Optimasi GPU di bawah.
- Sentence splitter memiliki beberapa penyimpangan kecil dari daftar di spesifikasi:
  - Singkatan `rp` ditambahkan.
  - Penanda enumerasi angka dibatasi maksimal 3 digit.
  - Kalimat yang diakhiri singkatan atau angka berpoin (misalnya "… Ibu." atau "… 5.") tidak dipecah. Ini *trade-off* agar tidak salah potong.
- Chunk semantic yang hanya berisi heading bisa tetap < 32 token bila tidak ada tetangga yang bisa digabung.
- **2026-12-03 — perbaikan OOM:** run semantic pertama terbunuh OOM saat memproses `5-tata-cara-penanganan-pelanggaran-etik-5-fix` (satu "kalimat" 8.039 token memberi padding batch 32 → RSS 5,5 GB). `Embedder` sekarang membatasi `max_seq_length` model ke 1.024 token dan memecah batch berdasarkan anggaran karakter (16.000) sehingga teks sangat panjang tidak lagi di-pad dengan puluhan kalimat pendek. Dokumen penyebab kini selesai dengan puncak RSS 2,35 GB (123 chunk, maks 512 token). Model dan vektor tidak berubah untuk chunk normal (< 512 token).

## Optimasi GPU (2026-12-05)

Semantic chunking di CPU sebelumnya butuh >5 jam 45 menit untuk 137/303 dokumen. Tiga perbaikan:

1. **`torch` CUDA.** `[tool.uv.sources]` CPU-only dihapus, diganti `torch-backend = "auto"` (uv memilih wheel CUDA bila driver NVIDIA terdeteksi, CPU bila tidak). Terpasang `torch 2.14.1+cu130`.
2. **`EMBEDDING_DEVICE` default deteksi.** `RAGConfig.embedding_device` kini `cuda` bila `torch.cuda.is_available()`, dan `$EMBEDDING_DEVICE` tetap menimpa. **Catatan:** `.env` sebelumnya berisi `EMBEDDING_DEVICE=cpu`, sehingga run pertama "GPU" sebenarnya masih di CPU — nilai itu kini `cuda`.
3. **Length-sorted batching.** Encoder mem-pad setiap batch ke teks terpanjang. `Embedder._batches` mengurutkan indeks menurut panjang teks (dengan batas `MAX_BATCH_CHARS`), lalu mengembalikan vektor ke urutan input. Pada dokumen 207k karakter: 62 s → 38 s.

Pengukuran pada `rencana-strategis-pens-2020-2024-revisi` (206.876 karakter, 212 chunk):

| Konfigurasi | Waktu | Catatan |
|---|---|---|
| CPU (baseline) | >27 menit (estimasi) | 749% CPU, GPU 0% |
| GPU, batch 32, tanpa sort | 62 s | pad ke 1024 token |
| GPU, batch 32 + length sort | 42–52 s | |
| GPU, batch 4 + length sort | 38 s | batch kecil = padding lebih sedikit |
| GPU + TF32 | 26–29 s | **tidak dipakai**: mengubah numerik, merusak reproducibility antar mesin |

Batch tetap 32 sesuai `docs/RAG_PIPELINE.md`; pengurutan panjang yang memberi percepatan, bukan batch size. Puncak VRAM 4,4 GB / 6 GB.
