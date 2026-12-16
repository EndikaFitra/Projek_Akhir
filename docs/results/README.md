# Hasil Eksperimen

Keluaran `eval.report` untuk run final `test-2026-12-09` (75 item test × 3 metode
chunking, 1 seed). Dihasilkan dengan:

```bash
cd backend
uv run python -m eval.report --run-dir ../artifacts/experiments/test-2026-12-09 --out ../docs/results
```

Run mentah (`responses_*.jsonl`, `scores_*.csv`, `judge_cache.jsonl`,
`run_manifest.json`) ada di `artifacts/experiments/test-2026-12-09/` yang bersifat
git-ignored; angka di bawah dapat direproduksi dari direktori run tersebut.

| Berkas | Isi |
|---|---|
| `summary.md` | Laporan lengkap: tabel 3×6 + gabungan, rincian per tipe, uji Friedman/Wilcoxon-Holm, keputusan, gambar, contoh kegagalan |
| `summary.json` | Rata-rata per metode (dipakai halaman Evaluasi aplikasi) |
| `stats.md` / `stats.json` | Uji statistik dan keputusan pemilihan metode |
| `tables/summary.{md,csv}` | 6 metrik × 3 metode (± std) + skor gabungan + n |
| `tables/per_type.{md,csv}` | Metrik yang sama dirinci per tipe pertanyaan |
| `figures/bar.png` | Diagram batang per metrik |
| `figures/radar.png` | Profil metrik ketiga metode |
| `figures/boxplot.png` | Sebaran skor gabungan per pertanyaan |
| `failures.md` | 10 item skor terendah per metode (analisis kualitatif § 6 butir 5) |

## Ringkasan

| Metode | Faithfulness | Ans Correctness | Ctx Recall | Ctx Precision | Ans Relevancy | Sem Similarity | Gabungan |
|---|---:|---:|---:|---:|---:|---:|---:|
| `recursive` | 0,745 | 0,580 | 0,811 | 0,806 | 0,824 | 0,783 | **0,758** |
| `hierarchical` | **0,859** | 0,557 | 0,731 | 0,750 | 0,732 | 0,775 | 0,734 |
| `semantic` | 0,736 | 0,548 | 0,731 | 0,776 | 0,752 | 0,776 | 0,720 |

- Friedman per metrik: signifikan hanya untuk `faithfulness` (p < 0,001) dan
  `answer_relevancy` (p = 0,042); skor gabungan tidak signifikan (p = 0,202).
- Wilcoxon-Holm skor gabungan: ketiga pasangan tidak berbeda signifikan.
- Keputusan § 6: `recursive` unggul tipis pada skor gabungan tetapi tidak berbeda
  signifikan dari peringkat 2, sehingga tie-break **Faithfulness → Answer
  Correctness → Context Recall** memilih **`hierarchical`**.
- Faithfulness metode terbaik 0,859 vs baseline 0,69 (Rahman et al., 2025),
  Δ +0,169 — korpus & dataset berbeda, jadi hanya indikasi.

Detail pelaksanaan, keterbatasan (1 seed), dan artefak: `docs/progress/TASK-12.md`.
