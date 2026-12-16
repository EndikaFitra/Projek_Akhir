# Laporan Eksperimen Perbandingan Metode Chunking

- Run: ../artifacts/experiments/test-2026-12-09
- Metode: recursive, hierarchical, semantic
- Item dinilai per metode: `recursive` 70, `hierarchical` 70, `semantic` 70

## Tabel Utama

| Metode | context_precision | context_recall | faithfulness | answer_relevancy | answer_correctness | semantic_similarity | Gabungan | n |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `recursive` | 0.806 ± 0.303 | 0.811 ± 0.358 | 0.745 ± 0.246 | 0.824 ± 0.175 | 0.580 ± 0.228 | 0.783 ± 0.099 | **0.758** | 70 |
| `hierarchical` | 0.750 ± 0.364 | 0.731 ± 0.423 | 0.859 ± 0.198 | 0.732 ± 0.297 | 0.557 ± 0.261 | 0.775 ± 0.101 | **0.734** | 70 |
| `semantic` | 0.776 ± 0.341 | 0.731 ± 0.414 | 0.736 ± 0.229 | 0.752 ± 0.281 | 0.548 ± 0.250 | 0.776 ± 0.114 | **0.720** | 70 |

## Rincian per Tipe

| Metode | Tipe | n | context_precision | context_recall | faithfulness | answer_relevancy | answer_correctness | semantic_similarity | Gabungan |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `recursive` | `factual` | 32 | 0.786 | 0.875 | 0.740 | 0.812 | 0.575 | 0.757 | 0.757 |
| `recursive` | `multi_hop` | 16 | 0.806 | 0.547 | 0.789 | 0.849 | 0.576 | 0.842 | 0.735 |
| `recursive` | `procedural` | 14 | 0.857 | 0.929 | 0.773 | 0.833 | 0.543 | 0.773 | 0.784 |
| `recursive` | `tabular` | 8 | 0.796 | 0.875 | 0.625 | 0.801 | 0.671 | 0.785 | 0.759 |
| `hierarchical` | `factual` | 32 | 0.725 | 0.781 | 0.913 | 0.757 | 0.574 | 0.747 | 0.750 |
| `hierarchical` | `multi_hop` | 16 | 0.595 | 0.369 | 0.805 | 0.622 | 0.457 | 0.806 | 0.609 |
| `hierarchical` | `procedural` | 14 | 0.963 | 0.950 | 0.867 | 0.818 | 0.605 | 0.796 | 0.833 |
| `hierarchical` | `tabular` | 8 | 0.788 | 0.875 | 0.735 | 0.705 | 0.601 | 0.791 | 0.749 |
| `semantic` | `factual` | 32 | 0.780 | 0.812 | 0.748 | 0.771 | 0.568 | 0.751 | 0.738 |
| `semantic` | `multi_hop` | 16 | 0.679 | 0.377 | 0.702 | 0.715 | 0.485 | 0.817 | 0.629 |
| `semantic` | `procedural` | 14 | 0.892 | 0.936 | 0.805 | 0.817 | 0.525 | 0.777 | 0.792 |
| `semantic` | `tabular` | 8 | 0.754 | 0.750 | 0.635 | 0.631 | 0.635 | 0.794 | 0.700 |

## Perbandingan Metode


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


## Gambar

![Bar](figures/bar.png)

![Radar](figures/radar.png)

![Boxplot](figures/boxplot.png)

## Contoh Kegagalan

Sepuluh item skor-gabungan terendah per metode (di luar item `unanswerable`). Ambang perhatian: faithfulness < 0.5.

### `recursive`

| ID | Tipe | Gabungan | Faith | AnsCorr | CtxRec | Hit@5 | Pertanyaan |
|---|---|---:|---:|---:|---:|---:|---|
| `Q078` | tabular | 0.189 | 0.250 | 0.176 | 0.000 | 1 | Apa gelar dan singkatan yang diberikan untuk Program Studi Sarjana Terapan Sains Data? |
| `Q039` | factual | 0.208 | 0.500 | 0.149 | 0.000 | 0 | Apa yang wajib disertakan mahasiswa jika nama pada sertifikat berbeda dari nama pada data akademik? |
| `Q028` | factual | 0.426 | 1.000 | 0.173 | 0.000 | 1 | Kapan Peraturan Akademik tersebut ditetapkan? |
| `Q066` | multi_hop | 0.470 | 0.917 | 0.201 | 0.000 | 0 | Bagaimana cakupan dan karakteristik Civitas Akademika dalam S1 dibandingkan dengan Sivitas akademika dalam S2? |
| `Q064` | multi_hop | 0.557 | 0.308 | 0.163 | 1.000 | 0 | Bagaimana PENS didefinisikan dalam kedua dokumen, dan apa perbedaan cakupan atau tujuan kelembagaan yang ditekankan oleh masing-masing definisi tersebut? |
| `Q032` | factual | 0.575 | 1.000 | 0.179 | 0.000 | 0 | Apa yang dimaksud dengan Direktur dalam peraturan tersebut? |
| `Q063` | multi_hop | 0.586 | 0.353 | 0.350 | 0.000 | 0 | Bagaimana prinsip kepedulian dan kontribusi kepada masyarakat bagi warga PENS diterjemahkan ke dalam kewajiban dosen pada kegiatan penelitian dan pengabdian kepada masyarakat? |
| `Q077` | multi_hop | 0.616 | 0.833 | 0.522 | 0.000 | 0 | Bagaimana status seseorang sebagai mahasiswa PENS dirumuskan jika menggabungkan definisi dalam kedua peraturan tersebut? |
| `Q011` | factual | 0.629 | 1.000 | 0.378 | 1.000 | 0 | Berapa bidang yang tercakup dalam Kode Etik dosen Politeknik Elektronika Negeri Surabaya? |
| `Q041` | procedural | 0.630 | 0.429 | 0.487 | 0.500 | 1 | Bagaimana cara menentukan kelulusan mahasiswa program Diploma atau Sarjana Terapan di PENS? |

**`Q078`** — Apa gelar dan singkatan yang diberikan untuk Program Studi Sarjana Terapan Sains Data?

- Jawaban: Maaf, informasi tersebut tidak ditemukan dalam dokumen peraturan yang tersedia. Dokumen **Gelar Akademik (2025), Bab II Pasal 2** tidak mencantumkan gelar dan singkatan untuk Program Studi Sarjana Terapan Sains Data. Silakan menghubungi ba…
- Referensi: Program Studi Sarjana Terapan Sains Data memperoleh gelar Sarjana Terapan Komputer dengan singkatan S.Tr.Kom.

**`Q039`** — Apa yang wajib disertakan mahasiswa jika nama pada sertifikat berbeda dari nama pada data akademik?

- Jawaban: Maaf, informasi tersebut tidak ditemukan dalam dokumen peraturan yang tersedia. Silakan menghubungi bagian akademik untuk memperoleh informasi mengenai dokumen yang wajib disertakan apabila nama pada sertifikat berbeda dari data akademik.
- Referensi: Mahasiswa wajib menyertakan surat keterangan dari penyelenggara.

**`Q028`** — Kapan Peraturan Akademik tersebut ditetapkan?

- Jawaban: Peraturan Akademik PENS 2024 ditetapkan pada 1 Agustus 2024 di Surabaya [1].
- Referensi: Peraturan Akademik tersebut ditetapkan pada 02 Januari 2023.

### `hierarchical`

| ID | Tipe | Gabungan | Faith | AnsCorr | CtxRec | Hit@5 | Pertanyaan |
|---|---|---:|---:|---:|---:|---:|---|
| `Q078` | tabular | 0.184 | 0.250 | 0.171 | 0.000 | 1 | Apa gelar dan singkatan yang diberikan untuk Program Studi Sarjana Terapan Sains Data? |
| `Q033` | factual | 0.203 | 0.333 | 0.177 | 0.000 | 0 | Siapa yang disebut sebagai mahasiswa PENS? |
| `Q062` | multi_hop | 0.221 | 0.500 | 0.165 | 0.000 | 0 | Bagaimana kewajiban etis umum warga PENS terkait integritas dan tata kelola diterapkan secara khusus oleh dosen dalam pelaksanaan penelitian? |
| `Q039` | factual | 0.242 | 0.750 | 0.140 | 0.000 | 0 | Apa yang wajib disertakan mahasiswa jika nama pada sertifikat berbeda dari nama pada data akademik? |
| `Q035` | factual | 0.279 | 0.800 | 0.174 | 0.000 | 0 | Kapan mahasiswa wajib mematuhi perintah dan petunjuk dosen? |
| `Q066` | multi_hop | 0.293 | 0.800 | 0.191 | 0.000 | 0 | Bagaimana cakupan dan karakteristik Civitas Akademika dalam S1 dibandingkan dengan Sivitas akademika dalam S2? |
| `Q076` | multi_hop | 0.302 | 0.857 | 0.191 | 0.000 | 0 | Berdasarkan kedua peraturan, apakah seseorang yang menjabat sebagai Kepala Unit termasuk Warga PENS? Jelaskan berdasarkan unsur yang membentuk definisi Kepala Unit dan cakupan Warga PENS.? |
| `Q067` | multi_hop | 0.317 | 0.750 | 0.190 | 0.000 | 0 | Bagaimana kedua dokumen mendefinisikan mahasiswa dan dosen PENS, serta kesamaan utama yang dapat disimpulkan dari kedua definisi tersebut? |
| `Q036` | factual | 0.361 | 0.500 | 0.166 | 0.000 | 0 | Siapa yang termasuk dalam Warga PENS? |
| `Q064` | multi_hop | 0.362 | 0.692 | 0.152 | 0.000 | 0 | Bagaimana PENS didefinisikan dalam kedua dokumen, dan apa perbedaan cakupan atau tujuan kelembagaan yang ditekankan oleh masing-masing definisi tersebut? |

**`Q078`** — Apa gelar dan singkatan yang diberikan untuk Program Studi Sarjana Terapan Sains Data?

- Jawaban: Maaf, informasi tersebut tidak ditemukan dalam dokumen peraturan yang tersedia. Dokumen menyebutkan pembukaan Program Studi Sains Data Terapan Program Sarjana Terapan, tetapi tidak mencantumkan gelar atau singkatannya [2] (Keputusan Menter…
- Referensi: Program Studi Sarjana Terapan Sains Data memperoleh gelar Sarjana Terapan Komputer dengan singkatan S.Tr.Kom.

**`Q033`** — Siapa yang disebut sebagai mahasiswa PENS?

- Jawaban: Maaf, informasi tersebut tidak ditemukan dalam dokumen peraturan yang tersedia. Silakan menghubungi bagian akademik PENS untuk memperoleh definisi atau ketentuan mengenai siapa yang disebut sebagai mahasiswa PENS.
- Referensi: Mahasiswa PENS adalah mahasiswa yang terdaftar aktif sebagai peserta didik di PENS.

**`Q062`** — Bagaimana kewajiban etis umum warga PENS terkait integritas dan tata kelola diterapkan secara khusus oleh dosen dalam pelaksanaan penelitian?

- Jawaban: Maaf, informasi tersebut tidak ditemukan dalam dokumen peraturan yang tersedia. Konteks hanya memuat definisi umum etika, kode etik, dan dosen, tetapi tidak menjelaskan kewajiban integritas dan tata kelola dosen dalam penelitian. Silakan m…
- Referensi: Warga PENS wajib bertanggung jawab, jujur, menjaga integritas, serta menaati prinsip tata kelola yang transparan, akuntabel, bertanggung jawab, independen, dan adil. Dalam penelitian, dosen menerapka…

### `semantic`

| ID | Tipe | Gabungan | Faith | AnsCorr | CtxRec | Hit@5 | Pertanyaan |
|---|---|---:|---:|---:|---:|---:|---|
| `Q012` | factual | 0.164 | 0.500 | 0.097 | 0.000 | 0 | Kapan Surat Keputusan dalam pedoman pelaksanaan SKEM Reguler ditetapkan? |
| `Q011` | factual | 0.199 | 0.667 | 0.105 | 0.000 | 0 | Berapa bidang yang tercakup dalam Kode Etik dosen Politeknik Elektronika Negeri Surabaya? |
| `Q032` | factual | 0.205 | 0.500 | 0.146 | 0.000 | 0 | Apa yang dimaksud dengan Direktur dalam peraturan tersebut? |
| `Q078` | tabular | 0.235 | 0.500 | 0.181 | 0.000 | 1 | Apa gelar dan singkatan yang diberikan untuk Program Studi Sarjana Terapan Sains Data? |
| `Q028` | factual | 0.258 | 0.750 | 0.160 | 0.000 | 0 | Kapan Peraturan Akademik tersebut ditetapkan? |
| `Q066` | multi_hop | 0.261 | 0.750 | 0.163 | 0.000 | 0 | Bagaimana cakupan dan karakteristik Civitas Akademika dalam S1 dibandingkan dengan Sivitas akademika dalam S2? |
| `Q087` | tabular | 0.336 | 0.000 | 0.153 | 1.000 | 1 | Menurut tabel skala penilaian Proposal Proyek Akhir dan Proyek Akhir 2 untuk jenjang Sarjana Terapan, kategori apa yang diberikan untuk nilai angka 0–65 dan berapa bobotnya? |
| `Q064` | multi_hop | 0.359 | 0.400 | 0.159 | 0.000 | 0 | Bagaimana PENS didefinisikan dalam kedua dokumen, dan apa perbedaan cakupan atau tujuan kelembagaan yang ditekankan oleh masing-masing definisi tersebut? |
| `Q076` | multi_hop | 0.422 | 0.833 | 0.199 | 0.000 | 0 | Berdasarkan kedua peraturan, apakah seseorang yang menjabat sebagai Kepala Unit termasuk Warga PENS? Jelaskan berdasarkan unsur yang membentuk definisi Kepala Unit dan cakupan Warga PENS.? |
| `Q077` | multi_hop | 0.456 | 0.600 | 0.294 | 0.000 | 0 | Bagaimana status seseorang sebagai mahasiswa PENS dirumuskan jika menggabungkan definisi dalam kedua peraturan tersebut? |

**`Q012`** — Kapan Surat Keputusan dalam pedoman pelaksanaan SKEM Reguler ditetapkan?

- Jawaban: Maaf, informasi tersebut tidak ditemukan dalam dokumen peraturan yang tersedia. Silakan menghubungi Bagian Akademik untuk memperoleh informasi mengenai tanggal penetapan Surat Keputusan SKEM Reguler.
- Referensi: 2 Juni 2026.

**`Q011`** — Berapa bidang yang tercakup dalam Kode Etik dosen Politeknik Elektronika Negeri Surabaya?

- Jawaban: Maaf, informasi tersebut tidak ditemukan dalam dokumen peraturan yang tersedia. Untuk mengetahui jumlah bidang yang tercakup dalam Kode Etik Dosen PENS, silakan menghubungi bagian akademik. Dokumen terbaru yang tersedia adalah Peraturan Di…
- Referensi: Tiga bidang.

**`Q032`** — Apa yang dimaksud dengan Direktur dalam peraturan tersebut?

- Jawaban: Maaf, informasi tersebut tidak ditemukan dalam dokumen peraturan yang tersedia. Silakan menghubungi bagian akademik untuk memperoleh penjelasan mengenai definisi Direktur.
- Referensi: Direktur adalah pimpinan tertinggi di lingkungan PENS, setara dengan Rektor.
