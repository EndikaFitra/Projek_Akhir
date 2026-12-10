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
