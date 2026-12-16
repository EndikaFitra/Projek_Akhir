# TASK-04 · Hierarchical chunker + LlamaParse

**Status:** selesai · **Branch:** `feat/TASK-04-hierarchical` · **Tanggal:** 2026-11-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `rag/chunking/hierarchical.py` | Dokumen dipecah tepat sebelum heading level 1–4 (BAB/Bagian/Paragraf/Pasal), heading tetap ada di teks (`strip_headers=False`). Pemecahan dilakukan berbasis offset karakter, bukan memanggil `MarkdownHeaderTextSplitter` langsung, karena splitter itu menulis ulang whitespace sehingga offset ke sumber hilang. Semantik pemecahannya sama. Heading induk yang langsung diikuti heading anak digabung dalam satu segmen, sedangkan Pasal tanpa isi (`Pasal 5 Cukup jelas`) tetap terpisah. Segmen > anggaran dipecah recursive (overlap 64) dan mewarisi metadata induk. Segmen < 32 token digabung ke segmen berikutnya dalam BAB yang sama, **kecuali** bila hasilnya memuat dua Pasal berbeda. Contextual header `"{title} > {BAB …} > {Pasal …}"` ditaruh di awal teks yang di-embed (dokumen non-peraturan memakai heading terdekat). Anggaran isi = 512 − token header − 2, jadi total ≤ 512. Metadata tambahan: `start`/`end` (offset isi di markdown) |
| `rag/parsing/llamaparse.py` | `parse_pdf` (async, `LlamaParse(result_type="markdown", language="id")`, `asyncio.wait_for` timeout, retry eksponensial, `LlamaParseError`) dan `parse_pdf_normalized` (hasilnya masuk `normalize_markdown` yang sama dengan korpus). Import `llama_cloud_services` di-lazy-load dan DeprecationWarning-nya diredam. Key diambil dari argumen atau env `LLAMA_CLOUD_API_KEY` |
| `rag/chunking/registry.py` | `hierarchical` terdaftar |
| Test | `test_chunking_hierarchical.py` (tidak ada chunk dengan dua Pasal, ≤ 512 token, `heading_path` selalu terisi, isi chunk menutup seluruh dokumen, metadata Pasal terwarisi, header dipadatkan). `test_parsing_llamaparse.py` (12 test, semuanya di-mock: retry, timeout, key, file, hasil kosong). `integration/test_hierarchical_real_docs.py` (AC pada `peraturan-akademik-2024`). `integration/test_llamaparse_real.py` (`slow`, dilewati bila key tidak ada) |

## Hasil

- Quality gate: ruff + format lulus, mypy bersih (46 file), pytest **172 passed** (1 `slow` di-deselect).
- `peraturan-akademik-2024`: 52 chunk, Pasal 1–38 semuanya muncul di metadata, **0 chunk berisi dua Pasal**.
- Seluruh korpus non-duplikat: 263 dokumen menjadi **4823 chunk** dalam ±8 detik. Tidak ada chunk > 512 token atau berisi dua Pasal, dan tidak ada teks yang tidak tercakup. Token chunk: mean 292, median 276, p95 503.

## Keterbatasan

- Ada 18 chunk < 32 token yang tidak bisa digabung tanpa melanggar batas Pasal atau BAB, misalnya Pasal pendek `Cukup jelas`. Batas Pasal lebih diprioritaskan daripada ukuran minimum.
- Bila header lengkap melebihi ¼ anggaran (judul dokumen sangat panjang), header dipadatkan menjadi `{title} > BAB V > Pasal 13` atau `BAB V > Pasal 13`.
- Test LlamaParse dengan API sungguhan belum dijalankan karena `LLAMA_CLOUD_API_KEY` belum di-set. Jalankan `uv run pytest -m slow tests/integration/test_llamaparse_real.py` setelah key tersedia.
- `llama-cloud-services` sudah *deprecated* oleh vendor (didukung sampai 2026-05-01; penggantinya `llama-cloud>=1.0`). Migrasi perlu dicatat di TECH_STACK bila API lama berhenti berfungsi.
