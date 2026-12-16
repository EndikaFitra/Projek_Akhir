# Product Requirements Document (PRD)

**Produk:** Chatbot Peraturan Akademik PENS berbasis RAG
**Versi dokumen:** 1.0 · **Sumber:** Proposal Proyek Akhir `[DRAF]SPPA_Endika_2.pdf`

---

## 1. Latar Belakang & Masalah

1. Sivitas akademika (mahasiswa, dosen, tendik) kesulitan mengakses dan memahami peraturan akademik yang panjang, hierarkis (Bab–Pasal–Ayat), dan legalistik.
2. Staf administrasi menjawab pertanyaan berulang yang jawabannya sudah ada di dokumen.
3. LLM murni rawan halusinasi; RAG mengatasinya, tetapi kualitasnya sangat dipengaruhi strategi chunking.
4. Penelitian acuan di PENS (Rahman et al., 2025 — GPT-4, Hierarchical chunking berbasis regex, Streamlit) mencapai *context precision* 0,87 tetapi *faithfulness* hanya 0,69, tanpa perbandingan metode chunking dan tanpa pemisahan backend–frontend.

## 2. Tujuan

| ID | Tujuan | Ukuran keberhasilan |
|---|---|---|
| G1 | Chatbot RAG yang menjawab pertanyaan peraturan akademik secara akurat & relevan | Jawaban beserta sitasi Pasal/Ayat; menolak menjawab jika konteks tidak cukup |
| G2 | Membandingkan Recursive vs Hierarchical vs Semantic chunking | 6 metrik RAGAS dihitung untuk ketiga metode pada dataset uji yang sama |
| G3 | Menentukan metode terbaik | Metode terbaik dipilih dengan aturan di [EVALUATION.md](EVALUATION.md) § 6 |
| G4 | Mengimplementasikan metode terbaik ke produk | Aplikasi web admin + user berjalan end-to-end dengan metode terpilih |
| G5 (target) | Melampaui baseline | Faithfulness > 0,69 pada metode terbaik |

## 3. Ruang Lingkup

### In scope
- Korpus: 303 dokumen markdown di `data/documents/` (peraturan akademik, statuta, peraturan direktur, SK, pedoman, kalender akademik, formulir, dsb. dari pens.ac.id).
- Pipeline RAG: parsing → chunking (3 metode) → embedding + BM25 → hybrid retrieval (RRF) → prompt → LLM.
- Evaluasi RAGAS: Context Precision, Context Recall, Faithfulness, Answer Correctness, Answer Relevancy, Semantic Similarity.
- Aplikasi web: Admin Dashboard & User Chat Interface, REST API, JWT + RBAC.

### Out of scope
- Fine-tuning LLM / embedding.
- Aplikasi mobile native, integrasi SSO kampus (bisa jadi pengembangan lanjutan).
- Multimodal (interpretasi gambar). Tabel HTML diperlakukan sebagai teks.
- Bahasa selain Indonesia (dokumen) — pertanyaan tetap diasumsikan Bahasa Indonesia.

## 4. Aktor & Peran

| Peran | Deskripsi | Hak akses |
|---|---|---|
| `admin` | Pengelola sistem/akademik | Login, CRUD dokumen, pilih metode chunking saat unggah, reindex, CRUD pengguna & peran, lihat log percakapan & evaluasi, dashboard |
| `user` | Mahasiswa / dosen / tendik | Login, bertanya, lihat & kelola riwayat sesi miliknya sendiri, beri feedback jawaban |

## 5. Kebutuhan Fungsional

### 5.1 Autentikasi & Otorisasi
- **FR-AUTH-1** Login dengan email + password → access token JWT (umur pendek) + refresh token.
- **FR-AUTH-2** Logout (revoke refresh token).
- **FR-AUTH-3** RBAC: endpoint `/admin/*` hanya untuk `admin`; user hanya dapat mengakses sesi miliknya.
- **FR-AUTH-4** Password di-hash (Argon2). Akun dapat dinonaktifkan oleh admin.
- **FR-AUTH-5** Seed akun admin awal dari env var.

### 5.2 Manajemen Dokumen (Admin)
- **FR-DOC-1** Daftar dokumen dalam tabel: judul, kategori, jumlah chunk, metode chunking, status pemrosesan (`uploaded → parsing → chunking → indexing → ready | failed`), tanggal.
- **FR-DOC-2** Unggah PDF (maks. 50 MB) atau Markdown; pilih metode chunking (default = metode terbaik dari eksperimen).
- **FR-DOC-3** Pemrosesan asinkron di background; status ter-update di UI (polling).
- **FR-DOC-4** Perbarui dokumen (ganti file → reindex), hapus dokumen (hapus juga chunk di ChromaDB & BM25).
- **FR-DOC-5** Aktif/nonaktifkan dokumen dari retrieval tanpa menghapus.
- **FR-DOC-6** Pratinjau chunk sebuah dokumen (teks + metadata hierarki).
- **FR-DOC-7** Bulk import korpus awal dari `data/documents/` via CLI.

### 5.3 Manajemen Pengguna (Admin)
- **FR-USR-1** Daftar pengguna + peran + status, pencarian, paginasi.
- **FR-USR-2** Tambah, ubah (nama, peran, status), reset password, hapus pengguna.

### 5.4 Chat (User)
- **FR-CHAT-1** Ajukan pertanyaan; jawaban di-stream secara real-time (SSE).
- **FR-CHAT-2** Setiap jawaban menyertakan **sitasi**: judul dokumen + Bab/Pasal/Ayat (jika ada) + cuplikan sumber; dapat diklik untuk melihat konteks.
- **FR-CHAT-3** Jika konteks tidak memadai, bot menyatakan tidak menemukan informasi di dokumen (tidak mengarang).
- **FR-CHAT-4** Percakapan multi-turn dalam satu sesi; pertanyaan lanjutan ditulis ulang menjadi pertanyaan mandiri (*query rewriting*) sebelum retrieval.
- **FR-CHAT-5** Riwayat: sidebar daftar sesi (judul otomatis dari pertanyaan pertama), buka ulang, ganti nama, hapus sesi.
- **FR-CHAT-6** Feedback 👍/👎 per jawaban (opsional komentar).

### 5.5 Evaluasi & Monitoring (Admin)
- **FR-EVAL-1** Halaman hasil eksperimen: tabel skor 6 metrik per metode + grafik.
- **FR-EVAL-2** Log interaksi: pertanyaan, konteks ter-retrieve, jawaban, latensi, token, feedback.
- **FR-EVAL-3** Jalankan evaluasi RAGAS online (sampel interaksi tanpa ground truth: faithfulness & answer relevancy) secara terjadwal/manual.
- **FR-EVAL-4** Dashboard ringkas: jumlah dokumen, chunk, pengguna, pertanyaan/hari, rata-rata latensi, rasio feedback positif.

### 5.6 Eksperimen (CLI, bukan UI)
- **FR-EXP-1** Bangun 3 indeks terpisah (satu per metode) dari korpus yang sama.
- **FR-EXP-2** Jalankan dataset uji terhadap ketiga konfigurasi, simpan semua respons mentah.
- **FR-EXP-3** Hitung metrik RAGAS, uji signifikansi statistik, ekspor tabel (CSV/Markdown) & grafik (PNG).

## 6. Kebutuhan Non-Fungsional

| ID | Kategori | Kebutuhan |
|---|---|---|
| NFR-1 | Latensi | Token pertama ≤ 3 dtk; jawaban lengkap p95 ≤ 15 dtk (tergantung LLM API) |
| NFR-2 | Retrieval | Hybrid retrieval (tanpa LLM) p95 ≤ 500 ms untuk korpus ± 20 rb chunk |
| NFR-3 | Keamanan | JWT HS256/RS256, Argon2, CORS whitelist, rate limit login & chat, validasi tipe/ukuran file, tidak ada secret di repo |
| NFR-4 | Reproduksibilitas | Eksperimen deterministik: seed, `temperature=0`, versi model & config dicatat di manifest run |
| NFR-5 | Maintainability | Backend–frontend terpisah, modular, type-checked, coverage unit test modul `rag/` ≥ 70% |
| NFR-6 | Deployability | `docker compose up` menjalankan seluruh stack |
| NFR-7 | Observability | Structured logging (JSON), request ID, log tiap tahap pipeline beserta durasi |
| NFR-8 | Privasi | Riwayat chat hanya dapat dilihat pemilik & admin; tidak mengirim data pengguna selain pertanyaan+konteks ke LLM |
| NFR-9 | UI | Responsif (desktop & mobile), Bahasa Indonesia |

## 7. Kriteria Sukses (Definition of Success)

1. Tabel perbandingan 3 metode × 6 metrik + uji statistik tersedia dan dapat direproduksi dari satu perintah.
2. Metode terbaik terpilih dan menjadi default produksi.
3. Demo end-to-end: admin unggah PDF → status `ready` → user bertanya → jawaban bersitasi muncul → tercatat di riwayat & log.
4. Semua quality gate di [CONVENTIONS.md](CONVENTIONS.md) lulus.

## 8. Asumsi

- Akses API LLM (OpenAI-compatible) dan MinerU Cloud API tersedia melalui API key.
- Korpus `.md` sudah merupakan hasil parsing berkualitas (MinerU); MinerU Cloud API hanya dipakai untuk unggahan PDF baru di produk.
- Dataset uji disusun (LLM-assisted) lalu **divalidasi manual** oleh peneliti.

## 9. Keputusan Terbuka

Catat keputusan yang diambil agent/peneliti di sini (tanggal, keputusan, alasan).

| # | Pertanyaan | Default sementara | Status |
|---|---|---|---|
| D1 | LLM generator yang dipakai (proposal tidak menyebut) | `gpt-4o-mini` via API OpenAI-compatible, dapat diganti via env | Perlu konfirmasi pembimbing |
| D2 | Model embedding multibahasa | `BAAI/bge-m3` (lokal, 1024 dim, 8k token) | Perlu konfirmasi |
| D3 | Cakupan korpus untuk retrieval: semua 303 dokumen atau hanya regulasi | Semua 303 dokumen diindeks; dataset uji fokus regulasi akademik | Perlu konfirmasi |
| D4 | Pendaftaran user: self-register atau dibuat admin | Dibuat oleh admin (sesuai use case proposal) | — |
| D5 | Proposal menyebut BM25 disimpan "di ChromaDB" | BM25 disimpan sebagai indeks terpisah (file persisten) di samping ChromaDB; lihat RAG_PIPELINE § 5 | — |
| D6 | Sumber hasil parsing PDF kehilangan sebagian heading Pasal (mis. `peraturan-akademik-2024`: heading Pasal 17 tidak ada sama sekali; Pasal 35 terselip di heading lain), padahal AC TASK-02 menuntut Pasal 1…N tanpa loncatan | (2026-11-03) Normalisasi deterministik: (a) baris yang isinya tepat `Pasal N` dijadikan heading; (b) `Pasal N Judul` yang terselip di akhir heading lain dipecah menjadi heading sendiri bila N = nomor berikutnya dalam urutan; (c) bila tepat **satu** nomor hilang di antara dua Pasal yang terdeteksi **dan** di Pasal sebelumnya ada tepat satu titik penomoran ayat mulai lagi dari `(1)` (setelah ayat ≥ 2), heading `Pasal N` (tanpa judul) disisipkan di titik itu dan dicatat sebagai *inferred* di `report.md`. Celah lain dilaporkan, tidak ditebak | Perlu konfirmasi peneliti (cek Pasal *inferred* terhadap PDF asli) |
| D7 | Ambang near-duplicate Jaccard 0,9 salah menandai `peraturan-akademik-2023` sebagai duplikat `perak-pens-2022` (0,905) dan SK BAN-PT prodi berbeda dari templat yang sama (0,925–0,958) | (2026-11-03, disetujui pengguna) Ambang dinaikkan ke **0,96** (duplikat sah di korpus ≥ 0,968) dan dokumen dengan `year` berbeda (keduanya diketahui) tidak pernah dianggap duplikat | Final |
| D8 | [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) tidak menetapkan nilai `ingestion_jobs.status/stage` dan `evaluation_runs.status`, serta menyebut "uuid7 jika tersedia" | (2026-12-03) `ingestion_jobs.status` = `pending/running/completed/failed` (varchar 20, default `pending`), `stage` = varchar 30 (default `queued`), `evaluation_runs.status` = varchar 20 (default `pending`) — divalidasi di service layer, bukan enum DB. PK memakai **UUIDv4** karena Python 3.12 belum menyediakan `uuid.uuid7` | — |
| D9 | API_SPEC § 4 menyebut upload `multipart/form-data` tetapi tidak menetapkan lokasi penyimpanan file, cara validasi MIME, atau skema `doc_key` untuk unggahan | (2026-12-03) File disimpan di `$UPLOAD_DIR` (default `artifacts/uploads/`) dengan nama `{sha256[:16]}{ekstensi}` sehingga unggahan identik berbagi file; `documents.file_path` menyimpan path absolut. Validasi: ekstensi `.pdf`/`.md`, PDF harus diawali `%PDF-`, ukuran ≤ `MAX_UPLOAD_BYTES` (50 MB), sha256 duplikat → 409 `DOCUMENT_EXISTS`. `doc_key` unggahan = slug judul + `-` + `sha256[:8]` (ditambah sufiks acak bila bentrok) sehingga idempoten per isi | — |
| D10 | API_SPEC § 3 menetapkan SSE tetapi tidak mengatur penyimpanan pesan saat stream, penanganan kegagalan pipeline/LLM, atau kunci rate limit | (2026-12-03) Pesan user dan placeholder asisten (`status=streaming`) disimpan sebelum stream; jawaban akhir ditulis lewat sesi DB baru karena sesi request ditutup sebelum body stream selesai. Kegagalan pipeline/LLM dikirim sebagai event `error` (`LLM_UNAVAILABLE`/`LLM_ERROR`) dan pesan asisten disimpan `status=error` dengan detail di `usage.error`; konteks retrieval tidak disimpan untuk jawaban gagal. Rate limit 20/menit dihitung per user lewat hash token Bearer (fallback ke alamat klien). Pipeline RAG di-cache per proses dan dibangun ulang bila jumlah chunk/timestamp dokumen berubah; model embedding dimuat lazy saat pesan pertama | — |
| D11 | API_SPEC § 6 tidak menetapkan format `summary` hasil eksperimen yang diimpor, arti beberapa counter `/admin/stats`, atau cara menyimpan perubahan `/admin/settings` | (2026-12-03) Import menerima `artifacts/experiments/{run_key}/summary.json` berbentuk `{metode: {metrik: skor}}` (atau dibungkus `{"methods": ...}`) maupun `summary.csv` dengan kolom `method` + kolom metrik; `run_manifest.json` disimpan apa adanya di `config`. Hasil disimpan sebagai satu baris `evaluation_results` per metode dan `run_type=offline`. Stats: `documents`/`chunks` hanya dokumen aktif, `questions_today` = pesan user sejak 00:00 UTC, `avg_latency_ms` = rata-rata `latency_ms.total` seluruh jawaban asisten, `positive_feedback_ratio` = 👍/(👍+👎), `questions_per_day` 7 hari UTC dengan hari kosong = 0. `/admin/settings` mengubah metode aktif **in-memory** (reset saat restart) sampai tabel pengaturan dibuat. Evaluasi online memakai RAGAS Faithfulness + Answer Relevancy dengan `EVAL_LLM_MODEL`; kegagalan judge (termasuk dependensi RAGAS yang belum sehat) menandai run `failed` dan alasannya di `summary.error` | — |
| D12 | FRONTEND_SPEC § 2 meminta trade-off penyimpanan token dicatat, dan TASK-20 belum menetapkan sumber tipe OpenAPI saat backend tidak berjalan | (2026-12-03) Access token disimpan **di memori** (variabel modul) dan refresh token di `localStorage` (`pens-rag.refresh-token`); refresh token dirotasi saat bootstrap dan pada 401 pertama, dengan single-flight agar beberapa request bersamaan tidak memakai token lama dua kali. Jika refresh gagal, sesi dibersihkan dan guard mengarahkan ke `/login`. Trade-off: `localStorage` rentan XSS (mitigasi: access token tidak persisten, refresh dicabut saat logout); cookie httpOnly ditunda. Tipe API dibuat dari `docs/openapi.json` yang ikut di-commit (`pnpm gen:api`), dengan `pnpm gen:api:live` untuk server berjalan. Toast memakai komponen ringan internal (tanpa dependency baru) | — |
| D13 | FRONTEND_SPEC § 3 menyebut dialog "teks chunk lengkap", tetapi kontrak sitasi di RAG_PIPELINE § 9 dan API_SPEC § 3 hanya mengirim `snippet` (200 karakter pertama) dan tidak ada endpoint untuk mengambil satu chunk | (2026-12-03) Dialog sitasi menampilkan `snippet` yang tersedia beserta judul dokumen dan lokasi `BAB > Pasal > Ayat`, dengan label "Cuplikan sumber" agar tidak diklaim sebagai teks penuh. Menampilkan chunk utuh memerlukan endpoint baru (mis. `GET /chat/messages/{id}/contexts` yang memeriksa kepemilikan) atau memperbesar payload sitasi; keduanya ditunda karena mengubah kontrak eksperimen/API_SPEC. UI juga memakai `[n]` sebagai tombol ke dialog yang sama, jadi AC "klik sitasi menampilkan teks sumber" terpenuhi dengan data yang ada | — |
| D14 | FRONTEND_SPEC § 4.2 menyebut tabel dokumen memakai TanStack Table, sedangkan TASK-22 hanya membutuhkan daftar + filter + paginasi server-side tanpa sorting/grouping | (2026-12-03) Tabel dokumen memakai komponen tabel semantik (`src/components/ui/table.tsx`) dan `Pagination`; TanStack Table belum dipakai agar tidak menambah kompleksitas API v9. Komponen dapat diganti tanpa mengubah kontrak API bila sorting/column visibility dibutuhkan | — |
