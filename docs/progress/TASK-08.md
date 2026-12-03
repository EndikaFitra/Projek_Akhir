# TASK-08 · Generasi, prompt, sitasi, `RAGPipeline`

**Status:** kode selesai; demo LLM nyata **tertunda** (API key kosong, indeks dense belum siap) · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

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

## Keterbatasan / Pekerjaan tertunda

- **Demo 5 pertanyaan nyata belum dijalankan**: `LLM_API_KEY` masih kosong, dan indeks dense belum dibuat. Setelah keduanya siap:
  ```bash
  cd backend
  uv run python -m rag.cli query --method hierarchical "Bagaimana prosedur cuti akademik?"
  ```
  Simpan 5 pertanyaan + jawaban + sitasi ke progress ini (atau `docs/progress/TASK-08-demo.md`).
- **AC "pertanyaan di luar korpus menghasilkan penolakan baku"** baru diuji dengan konteks kosong (tanpa LLM). Dengan korpus nyata, retrieval selalu mengembalikan 5 chunk, jadi penolakan bergantung pada kepatuhan LLM terhadap aturan prompt 2. Uji dengan "Siapa presiden Prancis?" saat key tersedia.
- Event `start` pipeline hanya berisi `rewritten_query`/`n_contexts`; `message_id`/`session_id` ditambahkan lapisan API (TASK-13).
- Query rewriting diuji dengan LLM palsu; perilaku nyata (dan biaya latensi) perlu diverifikasi saat key tersedia.
