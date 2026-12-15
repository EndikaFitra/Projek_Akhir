# Catatan Perbedaan & Revisi Draf SPPA (Bab 1–Bab 3) terhadap Implementasi Proyek

- **Dokumen acuan:** `[DRAF]SPPA_Endika.docx`
- **Tanggal audit:** 2026-12-15
- **Cakupan:** Bab 1 (Pendahuluan / Latar Belakang) sampai dengan Bab 3 (Desain Sistem / Perancangan), dibandingkan dengan spesifikasi (`docs/`) dan implementasi aktual (`backend/`, `frontend/`, `artifacts/experiments/test-2026-12-09/`).

---

## Ringkasan Kesesuaian

Secara substansi, pengerjaan proyek **sudah sesuai** dengan tujuan dan ruang lingkup SPPA:
- Dua luaran utama terpenuhi: eksperimen komparatif 3 metode chunking (`recursive`, `hierarchical`, `semantic`) dengan 6 metrik RAGAS pada pipeline identik, serta produk aplikasi web FastAPI + React dengan sisi Admin dan sisi Pengguna.
- Hasil run final (`test-2026-12-09`) memilih metode `hierarchical` (Faithfulness **0,859** vs baseline Rahman et al. 0,69; Δ +0,169).

Namun, terdapat sejumlah perbedaan teknis, celah metodologis yang perlu diperjelas di Bab 3, ketidaksinkronan antar-gambar/teks di SPPA, serta beberapa catatan teknis di proyek yang perlu dicatat dan ditindaklanjuti.

---

## 1. Bab 1 — Pendahuluan

| No | Bagian SPPA | Perbedaan / Temuan | Rekomendasi Revisi | Status |
|---|---|---|---|---|
| 1.1 | Latar Belakang | Menyebut "dokumen peraturan akademik", sedangkan korpus aktual (`data/documents/*.md`) berisi **303 dokumen** (263 non-duplikat) dari `pens.ac.id` yang mencakup peraturan akademik, statuta, peraturan direktur, kode etik, pedoman, kalender akademik, SK, dll. (62 dokumen berstruktur Pasal; dataset uji fokus pada 13 dokumen regulasi inti). | Perjelas singkat cakupan korpus dokumen kampus (peraturan akademik beserta dokumen regulasi/pedoman pendukung dari `pens.ac.id`) agar selaras dengan Bab 3 dan `docs/DATA_CORPUS.md`. | [ ] |
| 1.2 | Sistematika Penulisan | Masih terdapat kalimat instruksi template: *"Jelaskan tentang sistematika pembahasan dalam buku proyek akhir yang meliputi :"*. | Hapus kalimat instruksi template tersebut. | [ ] |
| 1.3 | Sistematika Penulisan (Tabel Bab 1) | Deskripsi Bab 1 hanya menyebut *"performa retrieval"*, belum menyertakan *"dan generasi jawaban"*. | Lengkapi menjadi *"performa retrieval dan generasi jawaban"* agar konsisten dengan judul, permasalahan, dan tujuan. | [ ] |
| 1.4 | Redaksi / Typo Bab 1 | Ditemukan typo: `"menganggung beban kerja"` (Latar Belakang), `"perguruan tnggi"` (Permasalahan poin 1), dan tidak ada spasi pada heading `"BAB 1PENDAHULUAN"`. | Perbaiki seluruh typo dan format spasi heading (`BAB 1 PENDAHULUAN`, `BAB 2 KAJIAN PUSTAKA`, `BAB 3 DESAIN SISTEM`). | [ ] |

---

## 2. Bab 2 — Kajian Pustaka

| No | Bagian SPPA | Perbedaan / Temuan | Rekomendasi Revisi | Status |
|---|---|---|---|---|
| 2.1 | Teori Penunjang — Hierarchical Chunking (Prioritas Tinggi) | SPPA mengkritik pendekatan berbasis regex pada Rahman et al. (2025) dan menyatakan penelitian ini memakai **LlamaParse** + **`MarkdownHeaderTextSplitter` dari LangChain**. <br><br>**Fakta implementasi:**<br>1. Korpus awal (303 `.md`) sudah berupa Markdown hasil parsing sebelumnya sehingga **tidak** diproses ulang lewat LlamaParse saat eksperimen; LlamaParse (`backend/rag/parsing/llamaparse.py`) hanya digunakan untuk unggahan PDF baru di produk.<br>2. Tahap normalisasi (`TASK-02`, `backend/rag/corpus/normalizer.py`) tetap memakai aturan deterministik/pola heading untuk menyeragamkan level heading (`#` BAB s.d. `####` Pasal) dan memulihkan 5 heading Pasal yang hilang (`PRD.md` D6).<br>3. `backend/rag/chunking/hierarchical.py` tidak memanggil `MarkdownHeaderTextSplitter` secara langsung, melainkan pemecah berbasis offset karakter dengan semantik setara (`strip_headers=False`) + *contextual header prefix* (`"{title} > {bab} > {pasal}"`) + batas 32–512 token. | Sesuaikan narasi Bab 2 & Bab 3 agar akurat secara teknis:<br>- Bedakan alur korpus awal (Markdown → normalisasi deterministik) dan alur unggahan PDF baru (PDF → LlamaParse → normalisasi yang sama).<br>- Jelaskan bahwa Hierarchical Chunking menggunakan pemecahan berbasis level header Markdown (setara `MarkdownHeaderTextSplitter` dengan pelacakan offset sumber) ditambah *contextual header* dan pembatasan ukuran token. | [ ] |
| 2.2 | Teori Penunjang — Semantic Chunking | SPPA hanya menyebut penggunaan `SemanticChunker` dari LangChain secara umum. <br><br>**Fakta implementasi:** `backend/rag/chunking/semantic.py` memakai perhitungan jarak kosinus dan ambang persentil ke-95 (`buffer_size=1`) dari `langchain_experimental.SemanticChunker`, dikombinasikan dengan **sentence splitter khusus Bahasa Indonesia** (`backend/rag/chunking/sentences.py` agar tidak memotong `Pasal 5 ayat (2)`, `dll.`, `No.`, `Rp.`) serta post-processing 32–512 token. | Tambahkan penjelasan adaptasi *sentence splitter* Bahasa Indonesia dan pembatasan token pada Bab 2/Bab 3 sebagai penguatan metodologi. | [ ] |
| 2.3 | Teori Penunjang — Model Embedding & LLM | Belum mencantumkan model embedding spesifik (`BAAI/bge-m3`), pustaka sparse retrieval (`rank-bm25` / BM25Okapi), serta model LLM generator & judge yang dipakai. | Tambahkan spesifikasi model yang dipakai di Bab 3 (atau rujukan ringkas di Bab 2) setelah memastikan nama resmi model LLM yang digunakan. | [ ] |
| 2.4 | Tabel 2.2 (Penelitian yang Diusulkan) | Menyebut target melampaui capaian faithfulness 0,69 pada Rahman et al. (2025) tanpa catatan perbedaan korpus/dataset. | Tambahkan catatan bahwa perbandingan terhadap baseline 0,69 bersifat indikatif karena perbedaan korpus dan dataset uji (sesuai `docs/EVALUATION.md` § 6). | [ ] |
| 2.5 | Redaksi / Typo Bab 2 | Heading `"Promt Engineering"` (kurang huruf `p`); spasi terputus/menyatu di Tabel 2.1 (`RAGAS(pre cision...)`, `HasilAnalisis`, `PeningkatanModel`). | Perbaiki menjadi `"Prompt Engineering"` dan rapikan teks/kolom di Tabel 2.1 dan Tabel 2.2. | [ ] |

---

## 3. Bab 3 — Desain Sistem / Perancangan

| No | Bagian SPPA | Perbedaan / Temuan | Rekomendasi Revisi | Status |
|---|---|---|---|---|
| 3.1 | Arsitektur Data Layer (Teks & Gambar 3.2) | **Inkonsisten internal & tidak sesuai implementasi:** Paragraf Data Layer awal & Gambar 3.1 memisahkan BM25 Index dari ChromaDB (benar), tetapi paragraf arsitektur (hal. Bab 3) dan **Gambar 3.2** menggabungkannya (*"ChromaDB menyimpan representasi vektor ... serta indeks BM25"*, kotak `"ChromaDB + BM25 index"`). Implementasi menyimpan BM25 secara terpisah (`artifacts/bm25/{method}.pkl`). | Ubah teks arsitektur dan **Gambar 3.2** agar ChromaDB (dense vector) dan BM25 Index (file persisten `rank-bm25`) ditampilkan sebagai komponen terpisah. Perbaiki juga typo `"data dayer"` dan `"Aplication Layer"`. | [ ] |
| 3.2 | Application Layer (Gambar 3.2) | Teks menyebut 4 modul (Auth, Document Management, RAG Orchestrator, Evaluation), tetapi **Gambar 3.2** hanya memuat 3 kotak (`Auth`, `Document Management`, `RAG Orchestrator`) — modul `User Management` dan `Evaluation Module` hilang, dan protokol hanya tertulis `REST API (HTTP/JSON)` tanpa **SSE**. | Perbarui **Gambar 3.2** agar memuat 5 modul (`Auth`, `Document Management`, `User Management`, `RAG Orchestrator`, `Evaluation Module`), komunikasi **REST API + SSE**, serta layanan eksternal (`LlamaParse API`, `LLM API`), mengacu pada `docs/ARCHITECTURE.md` § 1. | [ ] |
| 3.3 | Desain Sistem (Gambar 3.1) | Input hanya `Document (PDF)` tanpa tahap **Normalisasi Markdown**, alur query belum memuat **Query Rewriting** (multi-turn untuk produk), dan panah dua arah langsung antara `User`/`Query` ke `Relational Database` kurang jelas secara arsitektural. | Perbarui **Gambar 3.1** dan narasinya: dukung input PDF/Markdown, tambahkan tahap Normalisasi sebelum chunking, tambahkan Query Rewriting pada sisi produk, serta rapikan alur pencatatan interaksi/konteks/feedback ke PostgreSQL. | [ ] |
| 3.4 | Perancangan Use Case (Gambar 3.3 & 3.4) | Workflow Admin hanya menampilkan `Document Management` dan `User Management`. Workflow User hanya `Asking Question` dan `History Chat`. <br><br>**Fakta implementasi:** Admin juga memiliki **Dashboard**, **Log Percakapan**, **Evaluasi (offline & online)**, serta **Pengaturan Metode Chunking Aktif**; User juga memiliki fitur **Feedback (👍/👎)**, **Pratinjau Sitasi**, dan **Kelola Sesi** (ubah nama/hapus). | Perluas **Gambar 3.3**, **Gambar 3.4**, dan narasinya agar seluruh fitur yang diimplementasikan terdokumentasi. | [ ] |
| 3.5 | Penomoran Gambar Antarmuka | Nomor gambar melompat dari **Gambar 3.4** langsung ke **Gambar 3.6** (**Gambar 3.5 tidak ada**). | Rapikan seluruh penomoran gambar di Bab 3 secara berurutan dan perbarui rujukan nomor gambar di dalam teks. | [ ] |
| 3.6 | Jumlah Halaman Admin & Mockup Gambar 3.6 | Teks menyebut *"menyediakan akses ke **empat** halaman utama"*, tetapi daftar poin di bawahnya hanya memuat **2 halaman** (Manajemen Dokumen & Manajemen Pengguna) dan mockup Gambar 3.6–3.7 hanya menampilkan 2 menu sidebar. Di Gambar 3.6, kolom tabel belum memuat status pemrosesan dan metode chunking meski teks menyebutkannya. <br><br>**Fakta implementasi:** `AdminLayout.tsx` memiliki **5 halaman utama** (Dashboard, Dokumen, Pengguna, Log Percakapan, Evaluasi) + tombol Buka Chat; tabel dokumen memuat judul, kategori, tahun, metode chunking, jumlah chunk, status, aktif, aksi. | Ubah teks menjadi **5 halaman utama**, lengkapi deskripsi kelima halaman, dan perbarui wireframe (atau sertakan/sesuaikan dengan rancangan aktual pada `docs/screenshots/02` s.d. `06`). | [ ] |
| 3.7 | Peran Pengguna (Gambar 3.7 vs Skema DB) | Mockup **Gambar 3.7** menampilkan 3 peran: **`Admin`**, **`Dosen`**, **`Mahasiswa`**. <br><br>**Fakta implementasi:** `docs/DATABASE_SCHEMA.md` dan `AdminLayout.tsx` hanya mendefinisikan 2 peran pada enum `users.role`: **`admin`** (`Admin`) dan **`user`** (`Pengguna`). | **Sinkronkan:** ubah Gambar 3.7 menjadi 2 peran (`Admin` dan `Pengguna`) agar konsisten dengan database, RBAC Bab 2, dan Use Case Bab 3 (alternatif lain: tambahkan peran/afiliasi di DB & UI jika memang diminta pembimbing). | [ ] |
| 3.8 | Perancangan Evaluasi Sistem — Uji Statistik & Tie-Break (Prioritas Tinggi) | SPPA baru menjelaskan perbandingan skor rata-rata 6 metrik RAGAS dalam tabel/grafik, tanpa uji signifikansi statistik maupun aturan penentuan pemenang saat skor gabungan seri. <br><br>**Fakta eksperimen (`test-2026-12-09`):** `recursive` memperoleh skor gabungan tertinggi (0,758 vs `hierarchical` 0,734), tetapi selisih tidak signifikan secara statistik (Friedman p = 0,202; Wilcoxon-Holm p = 0,654). Metode `hierarchical` dipilih lewat aturan **tie-break: Faithfulness → Answer Correctness → Context Recall** (Faithfulness 0,859 vs 0,745, Friedman p < 0,001). | **Tambahkan ke Bab 3 Perancangan Evaluasi:**<br>1. Komposisi 5 tipe pertanyaan (`factual`, `procedural`, `multi_hop`, `tabular`, `unanswerable` dengan *refusal rate*), split dev/test, dan validasi manual.<br>2. Uji statistik **Friedman** per metrik dilanjutkan **Wilcoxon signed-rank dengan koreksi Holm** (α = 0,05).<br>3. Aturan keputusan pemilihan metode terbaik: skor gabungan rata-rata 6 metrik, dan jika tidak berbeda signifikan maka diterapkan prioritas **tie-break: Faithfulness → Answer Correctness → Context Recall** (`docs/EVALUATION.md` § 6). | [ ] |
| 3.9 | Perancangan Evaluasi Sistem — Definisi Input Metrik RAGAS | SPPA menulis: *"Context Precision dan Context Recall dihitung dengan membandingkan segmen yang berhasil di-retrieve terhadap segmen acuan"*. <br><br>**Fakta RAGAS (`docs/EVALUATION.md` § 4):** `LLMContextPrecisionWithReference` dan `LLMContextRecall` dievaluasi oleh LLM judge menggunakan `(question, contexts, reference)` (jawaban acuan). Pencocokan langsung terhadap `reference_contexts` dilakukan pada metrik pelengkap deterministik **Hit@5** dan **MRR** (token-F1 ≥ 0,5). | Perbaiki deskripsi input Context Precision & Context Recall agar sesuai definisi RAGAS, dan sebutkan Hit@5 & MRR sebagai metrik pelengkap (jika akan dilaporkan di Bab 4). | [ ] |

---

## 4. Catatan Teknis di Sisi Proyek / Eksperimen (Perlu Tindak Lanjut Sebelum Sidang)

Hal-hal berikut berada di sisi kode/eksperimen dan perlu dipastikan agar selaras dengan klaim di buku PA:

| No | Aspek | Temuan Aktual | Tindak Lanjut yang Disarankan | Status |
|---|---|---|---|---|
| 4.1 | Identitas Model LLM Eksperimen | `artifacts/experiments/test-2026-12-09/config.json` & `docs/progress/TASK-12.md` mencatat model generator **`gpt-6-luna`** dan judge **`gpt-6.2-sol`** (alias router OpenAI-compatible), sedangkan `docs/PRD.md` & `.env.example` menulis default `gpt-4o-mini` / `gpt-4o`. | Pastikan nama/spesifikasi resmi model di balik alias router tersebut agar dapat dituliskan secara valid dan transparan di laporan PA (atau pertimbangkan run ulang jika penguji mensyaratkan model dengan identitas publik standar). | [ ] |
| 4.2 | Pengujian PDF Nyata via LlamaParse | Pada `TASK-04.md` dan `TASK-26.md`, `LLAMA_CLOUD_API_KEY` belum diisi sehingga jalur unggah PDF baru teruji via mock (E2E menggunakan file `.md`). Selain itu paket `llama-cloud-services` sudah berstatus *deprecated* oleh vendor (penggantinya `llama-cloud>=1.0`). | Lakukan minimal 1× uji unggah PDF nyata end-to-end dengan API key aktif sebelum demo sidang (dan catat migrasi paket jika diperlukan). | [ ] |
| 4.3 | Kualitas Beberapa Item Dataset Uji | Pada `docs/results/summary.md`, ditemukan beberapa pertanyaan uji yang ambigu/mengandung sisa label internal generator, misalnya: `Q028` (*"Kapan Peraturan Akademik tersebut ditetapkan?"* tanpa menyebut edisi tahun) dan `Q066` (*"...dalam S1 dibandingkan dengan ... dalam S2"*). Selain itu run final memakai **1 seed** (bukan 3 seed). | Evaluasi apakah perlu membersihkan item ambigu tersebut untuk rerun, atau dokumentasikan secara eksplisit pada bagian analisis kegagalan & keterbatasan di Bab 4. | [ ] |
| 4.4 | Persistensi Pengaturan Metode Aktif | Berdasarkan `PRD.md` D11, perubahan `ACTIVE_CHUNKING_METHOD` lewat `PATCH /api/v1/admin/settings` saat ini masih bersifat *in-memory* (kembali ke nilai `.env` saat server restart). | Catat sebagai keterbatasan/pengembangan lanjutan, atau simpan ke tabel konfigurasi PostgreSQL bila ingin persisten saat demo. | [ ] |

---

## Referensi Internal Proyek

- `docs/PRD.md` (terutama § 9 Keputusan Terbuka D1–D14)
- `docs/ARCHITECTURE.md`
- `docs/DATA_CORPUS.md`
- `docs/RAG_PIPELINE.md`
- `docs/EVALUATION.md`
- `docs/DATABASE_SCHEMA.md`
- `docs/FRONTEND_SPEC.md`
- `docs/results/summary.md`
- `docs/progress/TASK-02.md`, `TASK-04.md`, `TASK-05.md`, `TASK-09.md`, `TASK-12.md`, `TASK-26.md`, `TASK-28.md`
