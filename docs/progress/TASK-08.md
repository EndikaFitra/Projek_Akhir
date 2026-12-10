# TASK-08 · Generasi, prompt, sitasi, `RAGPipeline`

**Status:** selesai — demo 5 pertanyaan nyata pada indeks penuh (termasuk penolakan) · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-05

## Ringkasan

| Komponen | Isi |
|---|---|
| `rag/generation/prompts.py` | `PROMPT_VERSION = "v1"`, `SYSTEM_PROMPT` persis seperti RAG_PIPELINE § 8, `REFUSAL_ANSWER` baku, `format_contexts` (blok bernomor `[n] ({title} — {heading_path})`) dan `build_user_prompt` (`KONTEKS:` … `PERTANYAAN:` … `JAWABAN:`) |
| `rag/generation/llm.py` | `get_chat_model(config, streaming=False)` → `ChatOpenAI(base_url, api_key, model, temperature=0, seed=42, timeout=60, max_retries=2)`; `MissingLLMKeyError` bila `LLM_API_KEY` kosong; `message_text` (string / content blocks) dan `extract_usage` (`usage_metadata` atau `response_metadata.token_usage`, nol bila tidak ada) |
| `rag/generation/citation.py` | `parse_citations(answer, contexts)`: regex `\[(\d+)\]`, buang nomor di luar 1..N, dedup urutan kemunculan pertama, `snippet` = 200 karakter pertama dengan whitespace dirapikan. `Citation` berisi `n, chunk_id, doc_id, title, bab, pasal, ayat, snippet` + `to_dict()` untuk SSE/API |
| `rag/generation/rewriter.py` | `rewrite_query`/`arewrite_query` untuk multi-turn (produk saja). Riwayat maksimal 3 pasang pesan (`MAX_HISTORY_PAIRS=3`). Tanpa riwayat → pertanyaan dikembalikan apa adanya tanpa memanggil LLM |
| `rag/pipeline.py` | `RAGPipeline(retriever, llm, method, mode, system_prompt)`: `answer()`, `aanswer()`, `astream()`. `astream` menghasilkan `StreamEvent` SSE: `start` (`rewritten_query`, `n_contexts`) → `token` (`delta`) → `citations` → `done` (`latency_ms`, `usage`), atau satu `error` (`LLM_ERROR`). Tanpa konteks → `REFUSAL_ANSWER` tanpa memanggil LLM. `RAGResult` sesuai § 9 + `prompt_version`/`chunking_method` |
| `rag/config.py` | `llm_base_url` (`$LLM_BASE_URL`), `llm_api_key` (`$LLM_API_KEY`), `llm_model` (`$LLM_MODEL`), `llm_temperature=0.0`, `llm_seed=42` |
| `rag/cli.py` | `uv run python -m rag.cli query [--method ...] [--mode hybrid|dense|sparse] "pertanyaan"` — mencetak jawaban, sitasi, latensi, usage; exit 1 dengan pesan jelas bila indeks atau API key belum ada |
| `RetrievedChunk` | Ditambah `doc_id` agar sitasi dapat menunjuk dokumen sumber tanpa membaca ulang metadata Chroma |
| Test | `test_generation.py` (13: prompt, sitasi, snippet, factory LLM, usage, rewriter) dan `test_pipeline.py` (7: sinkron/async, refusal tanpa LLM, rewrite, urutan event stream, error stream) |

## Hasil

- Quality gate: ruff + format lulus, mypy bersih (63 file), pytest **323 passed** (4 `slow` di-deselect).
- `SYSTEM_PROMPT` dicetak dan dibandingkan dengan RAG_PIPELINE § 8: identik (6 baris).
- Unit test sitasi: `[2]` sebelum `[1]` tetap dipertahankan urutannya, duplikat dan nomor di luar rentang dibuang, `chunk_id`/`doc_id`/`pasal`/`ayat` terisi.

### Demo 5 pertanyaan nyata (2026-12-05)

Dijalankan dengan `uv run python -m rag.cli query --method hierarchical "..."` pada indeks penuh (4823 chunk), LLM `gpt-6-luna` lewat router.

| # | Pertanyaan | Hasil | Sitasi |
|---|---|---|---|
| 1 | Bagaimana prosedur pengajuan cuti akademik bagi mahasiswa? | 6 langkah prosedur (tertulis ke Direktur ≤4 minggu sebelum semester berakhir, persetujuan Kaprodi, izin Direktur, 1 semester, maks 2 kali) | `[1]` Peraturan Akademik 2024, Pasal 31 ayat (1) |
| 2 | Apa saja syarat kelulusan program sarjana di PENS? | Lulus semua MK, 3 SKEM, PEPT ≥450, IPK ≥2,0 | `[1]` Pasal 30 ayat (1); `[5]` Pedoman SKEM Reguler |
| 3 | Siapa presiden Prancis? | **Penolakan baku** persis `REFUSAL_ANSWER` | — |
| 4 | Berapa SKS maksimal yang boleh diambil mahasiswa dengan IPK 3.5? | Penolakan baku + penjelasan bahwa dokumen hanya mengatur syarat kelulusan/predikat, bukan batas SKS | `[2]` Pasal 30 ayat (2) |
| 5 | Apa sanksi bagi mahasiswa yang melakukan pelanggaran akademik? | 8 tingkat sanksi (peringatan → pencabutan status permanen) + mekanisme Tim Khusus | `[3]` Pasal 34 ayat (1); `[4]` Peraturan Akademik 2023 Pasal 37 ayat (1) |

- **AC "penolakan baku untuk pertanyaan di luar korpus" terpenuhi** (baris 3, tanpa sitasi karena LLM tidak mengutip konteks).
- Baris 4 menunjukkan perilaku yang diinginkan: retrieval selalu mengembalikan 5 chunk, tetapi model menolak menjawab dan menjelaskan alasannya alih-alih mengarang batas SKS.
- Baris 5 mengutip dua tahun peraturan sekaligus; model menyebut 2024 sebagai yang terbaru. Ini konsekuensi korpus yang memuat versi 2023 dan 2024 — bukan bug sitasi, tetapi perlu diperhatikan saat menilai faithfulness.
- Latensi CLI 22–173 s per pertanyaan; angka ini **bukan** latensi retrieval (CLI memuat model bge-m3 + Chroma + BM25 dari nol setiap proses). Latensi retrieval terukur terpisah: p95 54 ms (TASK-07). Lonjakan 173 s pada baris 4 adalah latensi router LLM, bukan pipeline.

## Keterbatasan / Pekerjaan tertunda

- Demo dijalankan pada metode `hierarchical` saja (metode aktif sementara). Perbandingan kualitas jawaban antar metode adalah pekerjaan TASK-10.
- Latensi generasi bergantung pada router LLM dan sangat bervariasi (12–164 s pada 5 kueri yang sama). Untuk eksperimen, latensi generasi tidak dipakai sebagai metrik RAGAS; yang dilaporkan hanya latensi retrieval.
- Event `start` pipeline hanya berisi `rewritten_query`/`n_contexts`; `message_id`/`session_id` ditambahkan lapisan API (TASK-13).
- Query rewriting diuji dengan LLM palsu; perilaku nyata (dan biaya latensi) perlu diverifikasi saat key tersedia.
