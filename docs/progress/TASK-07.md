# TASK-07 · Hybrid retrieval + RRF

**Status:** kode selesai; AC latency korpus penuh **tertunda** (indeks dense belum dibuat) · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `rag/retrieval/rrf.py` | `reciprocal_rank_fusion(rankings, k=60)` sesuai RAG_PIPELINE § 6: skor `Σ 1/(k + rank)` (rank mulai 1), urut skor menurun, seri mempertahankan urutan kemunculan pertama |
| `rag/retrieval/dense.py` | `DenseRetriever(store, embedder).search(query, k)` → embed kueri (bge-m3, tanpa prefix) → `ChromaStore.query` (filter `is_active`) → daftar `chunk_id` terdekat |
| `rag/retrieval/sparse.py` | `SparseRetriever(index, allowed).search(query, k)` → `BM25Index.search` (tokenizer Indonesia, filter chunk aktif) |
| `rag/retrieval/hybrid.py` | `HybridRetriever`: dense top-20 + BM25 top-20 → RRF → `final_k=5`. Mode `hybrid` (default), `dense`, `sparse` untuk ablation. `search()` sinkron dan `asearch()` asinkron (keduanya paralel lewat `run_in_executor` + `asyncio.gather`). Mengembalikan `RetrievalResult(chunks, latency_ms{dense, sparse, fuse, total}, mode)`; tiap `RetrievedChunk` membawa `text`, `metadata`, `dense_rank`, `bm25_rank`, `rrf_score`. `from_artifacts(method)` memuat chunks + pkl BM25 + store Chroma + embedder, dan gagal jelas bila indeks belum ada |
| `rag/config.py` | `retrieval_top_k_dense=20`, `retrieval_top_k_sparse=20`, `retrieval_final_k=5`, `rrf_k=60` (sama untuk ketiga metode) |
| `rag/stores/bm25_store.py` | Perbaikan: `search` tidak lagi membuang skor negatif. `rank_bm25.BM25Okapi` memberi IDF negatif untuk kata yang muncul di >50% dokumen; dengan filter lama, kueri seperti `cuti` bisa mengembalikan hasil kosong. Skor 0 (tidak ada term yang cocok) tetap dibuang |
| Test | `test_rrf.py` (6), `test_retrieval.py` (14: dense, sparse, AC "Pasal 12" pada korpus mainan, fusion, final_k, mode ablation, async = sync, mode tidak dikenal, indeks belum ada). `integration/test_retrieval_real.py` (`slow`): AC "Pasal 12" via BM25 pada korpus nyata + p95 latensi hybrid |

## Hasil

- Quality gate: ruff + format lulus, mypy bersih (58 file), pytest **303 passed** (4 `slow` di-deselect).
- **AC "kueri `Pasal 12` → chunk Pasal 12 di top-5 via BM25" lulus pada metode aktif `hierarchical`** (BM25 dibangun dari 4823 chunk nyata):
  `test_pasal_12_in_top5_via_sparse` lulus; kelima hasil memiliki metadata `pasal = "Pasal 12"`:
  `b143281c1341aa1c`, `b91039aff03f9905`, `29a5382ec42439b3`, `bdc6dd3c9270679b`, `12721061dfff8875`.
- Catatan ablation BM25 pada `recursive` (3031 chunk): chunk "Pasal 12" terbaik berada di rank 23. Token `pasal` dan `12` sangat umum (nomor/tahun di header dokumen), sehingga IDF-nya kecil dan chunk dengan pengulangan angka menang. Tidak diubah karena komponen retrieval harus konstan dan mengikuti RAG_PIPELINE § 5–6; bila perlu ditingkatkan, lakukan sebagai tuning di dev set dan catat di `docs/EVALUATION.md` § Changelog.

## Keterbatasan / Pekerjaan tertunda

- **AC p95 latensi ≤ 500 ms belum diukur** karena koleksi Chroma belum terisi (menunggu `rag.cli index --method all`; embedding CPU ±4 jam untuk chunking semantic). Setelah indeks siap:
  ```bash
  cd backend
  uv run pytest -m slow tests/integration/test_retrieval_real.py -q -s
  ```
  Test mencetak `mean` dan `p95` latensi hybrid (20 kueri setelah warm-up) dan gagal bila p95 > 500 ms.
- `RetrievedChunk.metadata` berasal dari chunks JSONL, bukan dari Chroma; keduanya identik saat ingest. Bila metadata di Chroma diubah (mis. `is_active=false`), sumber kebenaran tetap metadata Chroma dan retrieval TASK-08 perlu mengambil metadata dari store.
