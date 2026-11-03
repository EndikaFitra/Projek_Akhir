# TASK-03 · Kontrak chunking & Recursive chunker

**Status:** selesai · **Branch:** `feat/TASK-03-chunking` · **Tanggal:** 2026-11-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `rag/chunking/base.py` | `Chunk` (frozen), `Chunker` Protocol, `NormalizedDocument` (= `CorpusDocument`). Token: `cl100k_base` (`count_tokens`, special token diperlakukan sebagai teks). `make_chunk_id` = `sha1(doc_id\|method\|index\|text)[:16]`. `HeadingMap.context_at(offset)` → `heading_path`, `bab` (`"BAB V"`), `pasal` (`"Pasal 25"`). `first_ayat` (`"(2)"`). `base_metadata`. `locate_pieces` (offset tiap potongan splitter). `merge_small_spans` |
| `rag/chunking/recursive.py` | `RecursiveCharacterTextSplitter.from_tiktoken_encoder` (512/64, separator `["\n\n", "\n", ". ", " ", ""]`). Heading tidak dipakai sebagai batas. Potongan yang ternyata > 512 token dipecah ulang. Chunk < 32 token digabung ke tetangganya selama hasilnya ≤ 512. Metadata hierarki diisi pasca-hoc dari offset karakter non-spasi pertama chunk. `metadata["start"]` = offset di markdown |
| `rag/chunking/registry.py` | `get_chunker(name, config)`, `register`, `available`. Saat ini hanya `recursive` |
| `rag/config.py` | `chunk_size=512`, `chunk_overlap=64`, `min_chunk_tokens=32` |
| Test | `tests/unit/test_chunking_recursive.py`: AC (≤ 512 token, cakupan seluruh teks, metadata `pasal` = heading Pasal yang melingkupi), id deterministik, overlap, teks berulang, registry |

## Hasil

- Quality gate: ruff + format lulus, mypy bersih (44 file), pytest **131 passed**.
- Seluruh korpus non-duplikat: 263 dokumen → **3031 chunk** dalam ±6,5 detik. Tidak ada chunk > 512 token dan tidak ada karakter non-spasi yang tidak tercakup. Token chunk: mean 418, median 470, p95 511, min 32. Ada 640 chunk dokumen peraturan yang ber-`pasal`.

## Keputusan / keterbatasan

- `pasal`/`bab`/`heading_path` mengikuti posisi **awal** chunk. Chunk recursive yang melintasi dua Pasal hanya mencatat Pasal pertamanya. Ini sesuai spesifikasi (§ 2.1: metadata untuk sitasi, tidak memengaruhi pemotongan).
- `ayat` adalah butir `(n)` pertama yang muncul di awal baris di dalam chunk, atau `None`.
- Offset dicari dengan pencarian *backtracking*: setiap potongan harus menyambung atau overlap dengan potongan sebelumnya. Cara ini dipakai karena pencarian `find` biasa salah tempat pada dokumen dengan teks berulang (cap/tabel hasil OCR).
- CLI `rag.cli chunk` dikerjakan di TASK-05.
