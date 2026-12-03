# TASK-09 · Dataset Uji

**Status:** tooling selesai, **menunggu validasi manusia** (AC ≥ 60 item tervalidasi belum terpenuhi) · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

Tooling draf dan validasi dataset uji dibuat sesuai [EVALUATION.md](../EVALUATION.md) § 3–3.1. Draf 97 item dihasilkan dari kutipan verbatim korpus (Pasal/bagian/tabel) dengan `gpt-6-luna`, lalu ditulis ke `artifacts/eval/draft/` untuk direview peneliti. **Belum ada `testset_v1.jsonl`** karena belum ada baris `validated=true`; sesuai AC, agent berhenti di sini dan meminta peneliti mereview.

| Berkas | Isi |
|---|---|
| `backend/eval/datasets/schema.py` | `QuestionItem` (pydantic, strict) + `QuestionType`, `Split`, proporsi tipe, teks penolakan kanonik |
| `backend/eval/datasets/excerpt.py` | Pemecah dokumen menjadi kutipan verbatim: `Pasal` untuk dokumen peraturan, heading untuk dokumen lain, blok tabel markdown; prioritas dokumen sesuai EVALUATION § 3 |
| `backend/eval/datasets/pools.py` | Alokasi kuota tipe (largest remainder), pool kutipan, pasangan multi-hop (beda dokumen, bukan versi/near-duplicate), perencanaan batch + oversample 1,25× |
| `backend/eval/datasets/generate_draft.py` | Generator draf LLM: kutipan diberi id `S1..Sn`, model hanya boleh mengutip id tersebut sehingga `reference_contexts` selalu teks dokumen; output JSONL + `review.csv` + `report.md`; `--plan-only` untuk inspeksi tanpa LLM |
| `backend/eval/datasets/build_testset.py` | Validasi `review.csv` → `testset_v1.jsonl`; hanya `validated=true`; split dev/test stratifikasi per tipe (seed 42, 20/80); laporan proporsi; menolak menulis bila < 60 item (kecuali `--allow-partial`) |
| `backend/rag/env.py` + `rag/cli.py` | Memuat `.env` untuk entry point `rag`/`eval` (sebelumnya hanya `app.core.config.Settings`) |
| `backend/tests/unit/test_eval_datasets.py` | 11 test: ekstraksi Pasal/tabel, kuota, perencanaan batch, parsing JSON LLM, pemetaan konteks, validasi CSV, split, round-trip JSONL |

## Hasil draf (2026-12-03)

Perintah:

```bash
cd backend
uv run python -m eval.datasets.generate_draft --target 100 --model gpt-6-luna --concurrency 3
```

Output `artifacts/eval/draft/`:

| Tipe | Target | Draf |
|---|---:|---:|
| `factual` | 40 | 40 |
| `procedural` | 20 | 17 |
| `multi_hop` | 20 | 20 |
| `tabular` | 10 | 10 |
| `unanswerable` | 10 | 10 |
| **Total** | **100** | **97** |

- 117 item valid dihasilkan; 97 dipilih setelah deduplikasi dan pemangkasan kuota.
- 13 dokumen sumber unik; 87 item answerable memiliki konteks, 10 `unanswerable` tanpa konteks.
- 1 batch tidak menghasilkan item yang dapat dipakai (procedural), sehingga 17/20.
- Model draf: `gpt-6-luna` via `LLM_BASE_URL` router. `EVAL_LLM_MODEL=gpt-9-luna` di `.env` **tidak tersedia** di router (404) dan tidak dipakai untuk draf; perlu diganti sebelum run RAGAS.

Pratinjau jalur build (bukan validasi manusia): seluruh 97 baris dipaksa `validated=true` di `/tmp`, lalu:

```bash
uv run python -m eval.datasets.build_testset \
  --review /tmp/opencode/review_preview.csv \
  --out /tmp/opencode/testset_preview.jsonl \
  --report /tmp/opencode/testset_preview_report.md --allow-partial
```

→ 97 item, 0 error, split 20% dev / 80% test per tipe (factual 8/32, procedural 3/14, multi_hop 4/16, tabular 2/8, unanswerable 2/8).

## Cara review peneliti

1. Buka `artifacts/eval/draft/review.csv` (97 baris).
2. Periksa `question`, `reference`, `reference_contexts`; koreksi teks bila perlu dan isi `notes`.
3. Set `validated=true` hanya untuk item yang benar-benar didukung kutipan.
4. Khusus `unanswerable`, pastikan jawabannya memang tidak ada di seluruh korpus.
5. Jalankan `uv run python -m eval.datasets.build_testset` (default minimal 60 item).
6. Commit `backend/eval/datasets/testset_v1.jsonl` setelah lolos.

## Verifikasi

- `ruff check`, `ruff format --check`, `mypy app rag eval` bersih.
- `pytest -q`: **460 passed**, 4 deselected.
- Perencanaan pada korpus nyata: 371 kutipan Pasal/bagian, 158 tabel, 41.263 pasangan multi-hop; 47 batch.
- Uji live satu batch per tipe memastikan prompt/parsing berjalan; contoh pertanyaan tercatat di `artifacts/eval/draft/report.md` dan `questions_draft.jsonl`.

## Keterbatasan

- **AC belum terpenuhi:** belum ada item tervalidasi. Draf tidak boleh dipakai untuk run akhir.
- Kualitas draf bervariasi: sebagian `procedural` berupa daftar syarat kelulusan, bukan langkah prosedural; sebagian `multi_hop` membandingkan dua dokumen kode etik yang mirip. Peneliti perlu mengoreksi/mereklasifikasi saat review.
- Pertanyaan `unanswerable` belum diverifikasi terhadap seluruh korpus secara otomatis; hanya instruksi prompt dan review manusia.
- Pemetaan konteks menjamin teks verbatim, tetapi relevansi konteks terhadap pertanyaan tetap perlu dinilai manusia.
- Generator memanggil ulang semua batch saat dijalankan lagi (belum ada resume per tipe); draf lama dipertahankan lebih dulu saat deduplikasi.
- 97 item berasal dari 13 dokumen prioritas; dokumen kategori lain (SK, formulir, RBA) belum menjadi sumber draf.
- `EVAL_LLM_MODEL` di `.env` belum valid untuk router; ini akan memblokir TASK-10/18 sampai diganti.
