# Desain Evaluasi & Eksperimen

## 1. Pertanyaan Penelitian

Bagaimana pengaruh metode chunking (Recursive, Hierarchical, Semantic) terhadap kualitas retrieval dan generasi jawaban chatbot RAG pada dokumen peraturan akademik berbahasa Indonesia, dan metode mana yang terbaik?

## 2. Variabel

| Jenis | Variabel |
|---|---|
| Bebas | Metode chunking: `recursive`, `hierarchical`, `semantic` |
| Terikat | Context Precision, Context Recall, Faithfulness, Answer Correctness, Answer Relevancy, Semantic Similarity |
| Terkontrol | Korpus ternormalisasi (`corpus_digest`), embedding `bge-m3`, hybrid BM25+dense+RRF (k=60, top 20/20 → 5), LLM generator + `temperature=0` + seed, prompt `PROMPT_VERSION`, dataset uji, judge LLM RAGAS, batas token chunk |

## 3. Dataset Uji (`backend/eval/datasets/testset_v1.jsonl`)

- **Target:** ≥ 100 pertanyaan (minimal 60), split **dev 20% / test 80%** (stratified per tipe).
- **Sumber:** dokumen regulasi akademik (peraturan akademik 2024 prioritas, statuta, peraturan direktur kemahasiswaan, kode etik, pedoman/panduan, kalender akademik).
- **Tipe & proporsi:**

| Tipe | Deskripsi | Proporsi |
|---|---|---|
| `factual` | Satu fakta di satu Pasal/Ayat ("Berapa masa studi maksimal D4?") | 40% |
| `procedural` | Langkah/prosedur ("Bagaimana mengajukan cuti akademik?") | 20% |
| `multi_hop` | Gabungan ≥ 2 Pasal / dokumen | 20% |
| `tabular` | Jawaban dari tabel (kalender, konversi nilai) | 10% |
| `unanswerable` | Tidak ada di korpus — jawaban acuan = penolakan | 10% |

- **Penyusunan:** draf dibuat dengan bantuan LLM (atau `ragas` testset generator) dari chunk dokumen sumber → **divalidasi & dikoreksi manual** oleh peneliti → kolom `validated=true`.
- **Ground-truth context ditulis sebagai kutipan teks dokumen**, **bukan** chunk_id, agar netral terhadap metode chunking.

```json
{
  "id": "Q001",
  "split": "test",
  "type": "factual",
  "question": "Berapa batas maksimal masa studi untuk program Sarjana Terapan?",
  "reference": "Masa studi program Sarjana Terapan paling lama 7 (tujuh) tahun akademik.",
  "reference_contexts": ["Pasal 5 ... (teks kutipan asli dari dokumen) ..."],
  "source_docs": ["peraturan-akademik-2024"],
  "source_pasal": ["Pasal 5"],
  "validated": true
}
```

### 3.1 Tooling Draf & Validasi

Draf dibuat otomatis dari kutipan verbatim (Pasal/bagian/tabel) dengan bantuan LLM,
lalu divalidasi manusia. `reference_contexts` selalu disalin dari teks dokumen, bukan
`chunk_id`, sehingga netral terhadap metode chunking.

```bash
cd backend
uv run python -m eval.datasets.generate_draft --target 100 --model gpt-6-luna
# Peneliti mengisi kolom validated=true pada artifacts/eval/draft/review.csv
uv run python -m eval.datasets.build_testset          # default menolak < 60 item
```

- `review.csv` memakai JSON array untuk `reference_contexts`, `source_docs`, dan
  `source_pasal`; alternatif pemisah `||` juga diterima.
- Split dev/test stratifikasi per tipe dengan seed tetap (`--seed 42`,
  `--dev-ratio 0.2`); gunakan `--keep-split` bila kolom `split` sudah diisi manual.
- `build_testset` hanya menulis `eval/datasets/testset_v1.jsonl` bila ≥ 60 item
  tervalidasi; `--allow-partial` tersedia untuk pratinjau.
- Laporan proporsi: `artifacts/eval/draft/report.md` (draf) dan
  `artifacts/eval/testset_report.md` (final).
- Entry point `rag`/`eval` memuat `.env` otomatis (`rag.env.load_env`).

## 4. Metrik RAGAS

| Metrik | Kelas RAGAS (verifikasi nama di versi terpasang) | Input | Tahap |
|---|---|---|---|
| Context Precision | `LLMContextPrecisionWithReference` | question, contexts, reference | Retrieval |
| Context Recall | `LLMContextRecall` | question, contexts, reference | Retrieval |
| Faithfulness | `Faithfulness` | question, answer, contexts | Generasi |
| Answer Relevancy | `ResponseRelevancy` | question, answer (+ embeddings) | Generasi |
| Answer Correctness | `AnswerCorrectness` | answer, reference | Generasi |
| Semantic Similarity | `SemanticSimilarity` | answer, reference (+ embeddings) | Generasi |

- **Judge LLM**: `EVAL_LLM_MODEL` (lebih kuat/berbeda dari generator), `temperature=0`. **Judge embeddings**: `bge-m3` (sama untuk ketiga metode).
- Pertanyaan `unanswerable` dilaporkan terpisah (tingkat penolakan benar) karena metrik konteks tidak bermakna.
- **Metrik tambahan non-LLM (pelengkap, murah, deterministik):** Hit@5 & MRR berbasis *string overlap* antara chunk ter-retrieve dan `reference_contexts` (token-F1 ≥ 0,5), latensi, jumlah token prompt.

## 5. Prosedur Run (`python -m eval.run`)

1. Validasi: `corpus_digest`, config, dan `testset` hash sama untuk semua metode; tolak run jika berbeda.
2. Untuk setiap metode × setiap pertanyaan **test**: panggil `RAGPipeline.answer()` (query rewriting off) → simpan `responses_{method}.jsonl` (question, answer, contexts, latency, usage).
3. Hitung RAGAS → `scores_{method}.csv` (per pertanyaan). Cache hasil judge untuk mencegah biaya ulang.
4. Ulangi generasi **3 kali** (seed berbeda) bila anggaran memungkinkan; laporkan mean ± std.
5. Agregasi → `summary.csv`, `summary.md`, grafik `bar_metrics.png`, `radar.png`, `boxplot_{metric}.png`.
6. `run_manifest.json`: run_id, timestamp, git commit, versi paket, semua parameter, digest.

Output: `artifacts/experiments/{run_id}/`.

### 5.1 Implementasi Runner (`eval/run.py`)

```bash
cd backend
uv run python -m eval.run --split dev --methods recursive,hierarchical,semantic
uv run python -m eval.run --split dev --methods recursive --limit 3 --no-judge  # smoke
```

- **Validasi variabel terkontrol.** `config.json` menyimpan digest test set, digest
  korpus, hash chunk per metode, parameter chunking/embedding/retrieval/generation,
  versi prompt, dan model judge. Run ulang dengan `--run-id` yang sama wajib identik;
  bila berbeda runner berhenti (exit 2) tanpa menimpa hasil.
- **Respons.** `responses_{method}.jsonl` menyimpan pertanyaan, jawaban, konteks
  ter-retrieve (chunk_id + teks + metadata), latensi, token, dan prompt version.
  Query rewriting selalu mati agar ketiga metode menerima pertanyaan yang sama.
- **Resume.** Baris yang sudah berhasil dilewati; baris `error` dicoba ulang.
  Skor judge di-cache di `judge_cache.jsonl` per (metrik, model, pertanyaan, jawaban,
  konteks, referensi), sehingga run ulang tidak memanggil LLM lagi.
- **Metrik.** Enam metrik RAGAS dari § 4 dihitung dengan `RAGASScorer` (instructor LLM
  `EVAL_LLM_MODEL`, embedding `bge-m3`). Item `unanswerable` tidak diberi metrik
  konteks; dilaporkan sebagai `refusal_rate`. Hit@5/MRR memakai token-F1 ≥ 0,5
  antara chunk ter-retrieve dan `reference_contexts`.
- **Output.** `scores_{method}.csv` (per pertanyaan), `summary_{method}.json`,
  `summary.csv` (long-form), `summary.md`, dan `run_manifest.json` (git commit,
  versi paket, konfigurasi, status). Statistik Friedman/Wilcoxon dan grafik
  ditambahkan di TASK-12 (`eval/stats.py`, `eval/report.py`).

### 5.2 Analisis Statistik (`eval/stats.py`)

```bash
cd backend
uv run python -m eval.stats --run-dir ../artifacts/experiments/{run_id}
# beberapa seed: ulangi --run-dir untuk setiap run, skor dirata-rata per (metode, item)
```

- **Input.** `scores_{method}.csv`; bila beberapa `--run-dir` diberikan, setiap
  metrik dirata-rata per `(metode, item)` sebelum diuji, sehingga unit analisis
  tetap pertanyaan (bukan run).
- **Uji.** Friedman per metrik (blok berpasangan = item yang punya skor di semua
  metode), lalu Wilcoxon signed-rank dua sisi untuk setiap pasangan metode dengan
  koreksi Holm. Guard: Friedman butuh ≥ 3 metode dan ≥ 2 blok, Wilcoxon dengan
  semua selisih nol menghasilkan p = 1.
- **Skor gabungan.** Rata-rata tak berbobot 6 metrik per item; item dengan metrik
  tidak lengkap dikeluarkan dari uji gabungan.
- **Keputusan.** Metode dengan skor gabungan tertinggi. Jika ada metode lain yang
  tidak kalah signifikan (Wilcoxon-Holm α = 0,05), tie-break memakai
  Faithfulness → Answer Correctness → Context Recall.
- **Output.** `stats.json` (semua angka) dan `stats.md` (tabel + keputusan).
  Baseline pembanding dapat diubah dengan `--baseline-faithfulness` (default 0,69).

### 5.3 Laporan (`eval/report.py`)

```bash
cd backend
uv run python -m eval.report --run-dir ../artifacts/experiments/{run_id} --out ../docs/results
```

- **Tabel.** `tables/summary.{md,csv}` (6 metrik ± std × 3 metode + gabungan) dan
  `tables/per_type.{md,csv}` (rincian per tipe pertanyaan).
- **Grafik.** `figures/bar.png` (batang per metrik), `figures/radar.png` (profil
  metrik), `figures/boxplot.png` (sebaran skor gabungan per pertanyaan). Backend
  `Agg`, aman dijalankan tanpa display.
- **Kegagalan.** `failures.md` memuat 10 item skor terendah per metode (di luar
  `unanswerable`) beserta jawaban, referensi, dan metriknya untuk analisis
  kualitatif § 6 butir 5.
- **Ringkasan.** `summary.md` menggabungkan tabel, statistik § 5.2, gambar, dan
  contoh kegagalan; juga ditulis `summary.json` untuk konsumsi aplikasi.



## 6. Analisis & Pemilihan Metode Terbaik

1. Tabel skor rata-rata 6 metrik × 3 metode (+ std, + rincian per tipe pertanyaan).
2. **Uji statistik**: Friedman test per metrik (data berpasangan per pertanyaan); jika signifikan (α = 0,05) lanjut Wilcoxon signed-rank berpasangan dengan koreksi Holm.
3. **Aturan keputusan**:
   - Skor gabungan = rata-rata tak berbobot 6 metrik.
   - Metode terbaik = skor gabungan tertinggi. Jika selisih dengan peringkat 2 tidak signifikan, prioritas tie-break: **Faithfulness → Answer Correctness → Context Recall**.
4. Bandingkan Faithfulness metode terbaik dengan baseline 0,69 (Rahman et al., 2025) — dengan catatan perbedaan korpus & dataset.
5. Analisis kualitatif: ≥ 10 contoh kegagalan per metode (chunk terpotong, Pasal terpisah dari Ayat, dll.).
6. Set `ACTIVE_CHUNKING_METHOD` ke metode terbaik dan catat di Changelog.

### 6.1 Hasil Run Final (`test-2026-12-09`)

Run: 75 item test × 3 metode, 1 seed, `gagal_generate=0` & `gagal_judge=0`.
Tabel lengkap, uji statistik, grafik, dan contoh kegagalan ada di
[`docs/results/`](results/); rincian pelaksanaan di
[`docs/progress/TASK-12.md`](progress/TASK-12.md).

| Metode | Faithfulness | Ans Correctness | Ctx Recall | Ctx Precision | Ans Relevancy | Sem Similarity | Gabungan |
|---|---:|---:|---:|---:|---:|---:|---:|
| `recursive` | 0,745 | 0,580 | 0,811 | 0,806 | 0,824 | 0,783 | **0,758** |
| `hierarchical` | **0,859** | 0,557 | 0,731 | 0,750 | 0,732 | 0,775 | 0,734 |
| `semantic` | 0,736 | 0,548 | 0,731 | 0,776 | 0,752 | 0,776 | 0,720 |

Friedman: signifikan untuk `faithfulness` (p<0,001) dan `answer_relevancy` (p=0,042);
skor gabungan tidak signifikan (p=0,202) dan ketiga pasangan Wilcoxon-Holm tidak
berbeda. Karena peringkat 1 (`recursive`) tidak berbeda signifikan dari peringkat 2,
tie-break § 6 butir 3 dipakai dan memilih **`hierarchical`** (faithfulness 0,859 vs
0,745). Faithfulness metode terbaik 0,859 vs baseline 0,69 → Δ +0,169 (korpus &
dataset berbeda, hanya indikasi).

## 7. Evaluasi Online (Produk)

- Endpoint admin memicu evaluasi sampel N interaksi terakhir: Faithfulness & Answer Relevancy (tanpa reference) → tabel `evaluation_results` (`run_type="online"`).
- Feedback 👍/👎 pengguna ditampilkan sebagai metrik pendukung.

## 8. Changelog Variabel Terkontrol

| Tanggal | Perubahan | Alasan | Run terdampak |
|---|---|---|---|
| 2026-12-03 | `ragas` 0.4.3 → 0.4.4 | 0.4.3 mengimpor `langchain_community.chat_models.vertexai` yang sudah dihapus di langchain-community 0.4.x sehingga RAGAS gagal dimuat; 0.4.4 tidak lagi mengimpor modul itu | Belum ada run final; evaluasi online TASK-18 memakai versi ini |
| 2026-12-03 | Model judge `gpt-9-luna` → `gpt-6.2-sol` | `gpt-9-luna` tidak tersedia di router (404); `gpt-6.2-sol` tersedia dan berbeda dari generator `gpt-6-luna` | Draf TASK-09 memakai `gpt-6-luna`; run RAGAS memakai `gpt-6.2-sol` |
| 2026-12-03 | Runner `eval/run.py` + cache judge | TASK-10; cache membuat resume tidak memanggil ulang LLM | Semua run eksperimen |
| 2026-12-05 | Embedding dihitung di GPU (`EMBEDDING_DEVICE=cuda`, CUDA 13, fp32); batch encoder diurutkan menurut panjang teks | Semantic chunking di CPU butuh >5 jam; pengurutan panjang memangkas padding tanpa mengubah vektor (masking), perbedaan hanya noise float | Belum ada run final; chunk recursive/hierarchical tidak terpengaruh (tidak memakai embedding) |
| 2026-12-06 | TASK-11 (tuning hyperparameter per metode) **dilewati** | Opsional di backlog. Tuning per metode akan mengubah variabel terkontrol per metode sehingga perbandingan tidak lagi memakai parameter identik; anggaran lebih baik dialokasikan ke run test set 3 metode. Parameter default dibekukan: recursive/hierarchical `chunk_size=512`, `overlap=64`; semantic `percentile=95` (lihat `docs/RAG_PIPELINE.md` § 3). | Run dev & test 2026-12-06 memakai parameter default |
| 2026-12-09 | Retry transien pada panggilan LLM (`eval/retry.py`) | Router OpenAI-compatible sempat membalas `503 temporarily overloaded upstream`; satu spike membuang satu item generate/judge. Hanya error transien (5xx/429/timeout) yang diulang (4 percobaan, backoff 15–120 s). Model, prompt, temperature, seed, dan retrieval **tidak berubah**. | Run `test-2026-12-09` (resume) |
| 2026-12-09 | Run test hanya **1 seed** (bukan 3) | § 5 butir 4 menyarankan 3 seed "bila anggaran memungkinkan"; judge ±2 menit/item (6 metrik serial) dan run penuh ±8 jam dengan 503 intermiten. Std yang dilaporkan adalah sebaran antar pertanyaan. | Run `test-2026-12-09` |
