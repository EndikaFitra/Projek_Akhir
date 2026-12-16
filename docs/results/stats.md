## Perbandingan Metode

| Metode | context_precision | context_recall | faithfulness | answer_relevancy | answer_correctness | semantic_similarity | Gabungan | n |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `recursive` | 0.806 ± 0.303 | 0.811 ± 0.358 | 0.745 ± 0.246 | 0.824 ± 0.175 | 0.580 ± 0.228 | 0.783 ± 0.099 | **0.758** | 70 |
| `hierarchical` | 0.750 ± 0.364 | 0.731 ± 0.423 | 0.859 ± 0.198 | 0.732 ± 0.297 | 0.557 ± 0.261 | 0.775 ± 0.101 | **0.734** | 70 |
| `semantic` | 0.776 ± 0.341 | 0.731 ± 0.414 | 0.736 ± 0.229 | 0.752 ± 0.281 | 0.548 ± 0.250 | 0.776 ± 0.114 | **0.720** | 70 |


### Uji Friedman per Metrik

| Metrik | χ² | p | n | Status |
|---|---:|---:|---:|---|
| `context_precision` | 1.558 | 0.459 | 70 | tidak signifikan |
| `context_recall` | 3.556 | 0.169 | 70 | tidak signifikan |
| `faithfulness` | 21.160 | <0,001 | 70 | signifikan |
| `answer_relevancy` | 6.339 | 0.042 | 70 | signifikan |
| `answer_correctness` | 2.257 | 0.323 | 70 | tidak signifikan |
| `semantic_similarity` | 0.200 | 0.905 | 70 | tidak signifikan |
| `composite` | 3.200 | 0.202 | 70 | tidak signifikan |

### Wilcoxon Berpasangan — Skor Gabungan (Holm)

| A | B | n | median(A-B) | p | p Holm | Keputusan |
|---|---|---:|---:|---:|---:|---|
| `recursive` | `hierarchical` | 70 | -0.009 | 0.654 | 0.654 | tidak berbeda |
| `recursive` | `semantic` | 70 | 0.010 | 0.051 | 0.153 | tidak berbeda |
| `hierarchical` | `semantic` | 70 | 0.019 | 0.156 | 0.312 | tidak berbeda |

### Keputusan

- Metode terbaik: **`hierarchical`** (seri statistik dengan peringkat 2; tie-break Faithfulness -> Answer Correctness -> Context Recall).
- Faithfulness metode terbaik: **0.859** vs baseline 0.690 (Δ 0.169, catatan: korpus & dataset berbeda).
