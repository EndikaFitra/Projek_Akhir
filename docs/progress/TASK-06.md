# TASK-06 · Indexing dense (Chroma) & sparse (BM25)

**Status:** kode selesai, run korpus penuh **tertunda** (embedding CPU lambat) · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `rag/stores/chroma_store.py` | `ChromaStore` membungkus satu koleksi `chunks_{method}` dengan `metadata={"hnsw:space": "cosine"}`. `upsert` memproses batch (default `chroma_batch_size=256`), `delete_by_doc`, `delete_ids`, `delete_stale` (hapus vektor yang tidak ada di chunk set saat ini → re-index idempoten), `count`, `ids`, dan `query(embedding, k, where={"is_active": True})` yang mengembalikan `Hit(chunk_id, text, metadata, distance)`. Metadata hanya nilai primitif: `heading_path` digabung `" > "`, nilai `None` dibuang |
| `rag/stores/bm25_store.py` | `tokenize_id` (lowercase → regex `\d+(?:[.,]\d+)+|[^\W_]+` → buang stopword) sehingga `pasal 12`, `bab iv`, dan bilangan desimal tetap satu token. `BM25Index` menyimpan `{version, method, chunk_ids, tokenized_corpus, bm25}` ke `artifacts/bm25/{method}.pkl` secara atomik (`.tmp` + replace, di bawah lock). `build_index` memakai `BM25Okapi(k1=1.5, b=0.75)`; `search` mengembalikan skor tertinggi lebih dulu, mendukung filter `allowed` (chunk aktif) |
| `rag/retrieval/stopwords_id.txt` | 255 stopword fungsi Bahasa Indonesia, satu per baris. Tidak memuat kata isi (`mahasiswa`, `pasal`, `akademik`, `kuliah`, `bab`, `ayat`, …) |
| `rag/indexing/pipeline.py` | `load_chunks`, `index_method` (hapus stale → embed batch → upsert Chroma → bangun + simpan BM25), `index_methods`, dan `update_index_manifest`. Manifest di `artifacts/index/manifest.json`: per metode `collection`, `n_chunks`, `n_chroma`, `n_bm25`, `n_deleted`, hash file chunks/pkl, durasi, plus parameter embedding/Chroma/BM25 |
| `rag/config.py` | `chroma_host` (`$CHROMA_HOST`, default `localhost`), `chroma_port` (`$CHROMA_PORT`, default `8001`), `chroma_batch_size=256`, `bm25_k1=1.5`, `bm25_b=0.75`; properti `chunks_dir`, `bm25_dir`, `index_dir` |
| `rag/cli.py` | `uv run python -m rag.cli index --method {recursive,hierarchical,semantic,all} [--chunks DIR] [--chroma-host HOST] [--chroma-port PORT]` |
| Test | `test_chroma_store.py` (10 test, Chroma `PersistentClient` lokal: metadata primitif, upsert idempoten, query urut jarak, filter `is_active`, delete by doc/stale, koleksi kosong), `test_bm25_store.py` (23 test: tokenizer, stopword, roundtrip pkl, versi tidak dikenal, ranking, filter `allowed`), `test_indexing.py` (7 test: manifest, idempoten, hapus stale, tolak chunk metode lain, CLI dengan Chroma lokal + embedder palsu) |

## Hasil

- Quality gate: ruff + format lulus, mypy bersih (54 file), pytest **286 passed** (2 `slow` di-deselect).
- Uji jalur HTTP nyata (Chroma server `localhost:8001`, embedder palsu, 3 chunk): `n_chunks=3, n_chroma=3, n_bm25=3`; re-index → `n_chroma=3, n_deleted=0`; manifest terisi dan `chunks_recursive` dibersihkan setelah uji.

## Keterbatasan / Pekerjaan tertunda

- **AC "3 koleksi Chroma terisi sejumlah chunk di manifest" belum dijalankan pada korpus penuh.** Embedding bge-m3 di CPU ±1 dokumen/menit untuk chunking semantic; total tiga metode diperkirakan beberapa jam. Setelah run selesai, jalankan:
  ```bash
  cd backend
  uv run python -m rag.cli chunk --method semantic      # bila semantic.jsonl belum ada
  uv run python -m rag.cli index --method all
  ```
  Lalu periksa `artifacts/index/manifest.json` (`n_chunks == n_chroma == n_bm25` per metode) dan ulangi `index` sekali untuk membuktikan `n_deleted=0` dan jumlah tidak berlipat.
- Metadata vektor belum memuat `document_uuid` karena tabel `documents` (Postgres) baru ada di TASK-08; saat ini identitas dokumen memakai `doc_id` (slug). Tambahkan saat mirror `chunks`/`documents` dibuat.
- `is_active` selalu `true` saat ingest. Penonaktifan dokumen (admin) perlu `collection.update(metadatas=...)` dan belum diimplementasikan di task ini.
- `build_index` menolak korpus tanpa token yang tersisa setelah stopword atau dengan `chunk_id` duplikat (`ValueError`) — lebih baik gagal jelas daripada BM25 membagi nol.
