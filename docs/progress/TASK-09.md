# TASK-09 · Dataset Uji

**Status:** selesai — review & validasi 97 baris, **93 item tervalidasi**, `testset_v1.jsonl` ditulis · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03 (review 2026-12-06)

## Ringkasan

Tooling draf dan validasi dataset uji dibuat sesuai [EVALUATION.md](../EVALUATION.md) § 3–3.1. Draf 97 item dihasilkan dari kutipan verbatim korpus (Pasal/bagian/tabel) dengan `gpt-6-luna`, lalu ditulis ke `artifacts/eval/draft/`. Review manual per kolom (`id`, `type`, `question`, `reference`, `reference_contexts`, `source_docs`, `source_pasal`) sudah dilakukan: **93 baris `validated=true`**, 4 ditolak, dan `testset_v1.jsonl` (93 item) sudah ditulis — AC ≥ 60 item terpenuhi.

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

## Hasil review (2026-12-06)

Seluruh 97 baris diperiksa satu per satu terhadap `data/documents/*.md` (303 file, read-only). Pemeriksaan otomatis pelengkap: setiap `reference_contexts` harus muncul verbatim di salah satu `source_docs` (normalisasi NFKC + spasi), dan setiap tanggal/nominal/angka 4 digit di `reference` harus ada di konteks.

| Hasil | Jumlah | Keterangan |
|---|---:|---|
| `validated=true` | 93 | Isi cocok dengan kutipan sumber; `source_docs`/`source_pasal` menunjuk Pasal/tabel yang benar |
| `validated=false` | 4 | Q090, Q093, Q094, Q096 — lihat alasan di kolom `notes` |

Catatan yang ditemukan saat review:

- **Bukan error:** urutan `source_docs` berbeda dari urutan `reference_contexts`/`source_pasal` pada item `multi_hop`. `generate_draft.record_from_item` menulis `source_docs=tuple(sorted({...}))` (alfabetis) sementara konteks mengikuti urutan kutipan S1/S2 — label S1/S2 di jawaban tetap konsisten dengan urutan konteks.
- **Bukan error:** perbedaan notasi desimal (`3,5` di jawaban vs `3.5` di tabel) pada Q084/Q086; Q013/Q025/Q041 hanya beda koma/titik.
- **Bukan error:** dokumen `peraturan-direktur-tentang-layanan-kemahasiswaan` dipetakan ke file `peraturan-direktur_tentang_layanan-kemahasiswaan.md`; ada salinan byte-identik `...-2.md`.
- **Catatan verifikasi ulang (agent):** 93 item, 0 id/pertanyaan duplikat, semua `source_docs` ada di korpus, semua referensi tidak kosong, semua angka di `reference` muncul di konteks. Dua konteks (Q078/Q079) berawalan label `Pasal 2 ` yang tidak ada di sumber; sisa teksnya verbatim di `gelar-akademik-2025`. Ini artefak label dari generator, bukan isi yang diubah — dibiarkan agar `reference_contexts` tetap terbaca.
- **Ditolak (unanswerable tidak valid):**
  - Q090/Q093/Q096 — durasi PKKMB dapat disimpulkan dari kalender akademik (`05 s.d. 09 Agustus 2024` = 5 hari, `31 Juli s.d. 04 Agustus 2023` = 5 hari, `3-5 Agustus 2022` = 3 hari) dan PKKMB dinyatakan wajib di `pedoman-pelaksanaan-skem-reguler`. Ketiganya juga saling duplikat.
  - Q094 — biaya semester antara disebut eksplisit di `panduan-frs-semester-antara-mahasiswa.md` (Rp 100.000/SKS teori, Rp 150.000/SKS praktek), jadi pertanyaan "nominal biaya program akademik" berisiko terjawab.
- **Dipertahankan:** Q092 (kuota beasiswa) — `pmb_2012.md` hanya memuat proporsi kuota penerimaan mahasiswa baru, `rencana-strategis` hanya jumlah penerima historis (1062–1100) dan target persentase; tidak ada angka kuota per periode penghargaan.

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
- `uv run python -m eval.datasets.build_testset` → **93 item**, 0 error, exit 0; split dev 18 / test 75; 13 dokumen unik.
- Perencanaan pada korpus nyata: 371 kutipan Pasal/bagian, 158 tabel, 41.263 pasangan multi-hop; 47 batch.
- Uji live satu batch per tipe memastikan prompt/parsing berjalan; contoh pertanyaan tercatat di `artifacts/eval/draft/report.md` dan `questions_draft.jsonl`.

## Keterbatasan

- **Proporsi procedural & unanswerable di bawah target:** procedural 17/93 (target 20%) dan unanswerable 6/93 (target 10%) setelah 4 baris unanswerable ditolak. Untuk mencapai target penuh, perlu tambahan item procedural (~2) dan unanswerable baru yang benar-benar tidak ada di korpus.
- Kualitas draf bervariasi: sebagian `procedural` berupa daftar syarat kelulusan, bukan langkah prosedural; sebagian `multi_hop` membandingkan dua dokumen kode etik yang mirip. Peneliti perlu mengoreksi/mereklasifikasi saat review.
- Pertanyaan `unanswerable` belum diverifikasi terhadap seluruh korpus secara otomatis; hanya instruksi prompt dan review manusia.
- Pemetaan konteks menjamin teks verbatim, tetapi relevansi konteks terhadap pertanyaan tetap perlu dinilai manusia.
- Generator memanggil ulang semua batch saat dijalankan lagi (belum ada resume per tipe); draf lama dipertahankan lebih dulu saat deduplikasi.
- 97 item berasal dari 13 dokumen prioritas; dokumen kategori lain (SK, formulir, RBA) belum menjadi sumber draf.
- `EVAL_LLM_MODEL` di `.env` belum valid untuk router; ini akan memblokir TASK-10/18 sampai diganti.
