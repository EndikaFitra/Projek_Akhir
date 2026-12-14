# Spesifikasi Frontend

React + TypeScript (strict) + Vite + TailwindCSS + shadcn/ui. Semua teks UI Bahasa Indonesia. Responsif.

## 1. Routing

| Path | Akses | Halaman |
|---|---|---|
| `/login` | publik | Login |
| `/chat` , `/chat/:sessionId` | user, admin | User Chat Interface |
| `/admin` | admin | Dashboard ringkas |
| `/admin/documents` | admin | Manajemen Dokumen |
| `/admin/documents/:id` | admin | Detail dokumen + pratinjau chunk |
| `/admin/users` | admin | Manajemen Pengguna |
| `/admin/conversations` | admin | Log percakapan |
| `/admin/evaluation` | admin | Hasil evaluasi & perbandingan metode |
| `*` | – | 404 |

Setelah login: `admin` → `/admin`, `user` → `/chat`. Guard `<RequireAuth roles={[...]}/>`.

## 2. Auth
- Access token di memori (state), refresh token di `localStorage` (catat trade-off; alternatif httpOnly cookie jika waktu memungkinkan).
- Interceptor: 401 → coba `/auth/refresh` sekali → ulangi request; gagal → logout ke `/login`.

## 3. User Chat Interface (Proposal Gambar 3.8)

Layout dua kolom:
- **Sidebar kiri** (collapsible di mobile): tombol "Percakapan Baru", daftar sesi (judul, waktu relatif), menu rename/hapus, profil + logout di bawah.
- **Area utama**:
  - Daftar pesan sebagai **chat bubble** (user kanan, bot kiri), auto-scroll.
  - Jawaban bot dirender markdown; penanda `[n]` menjadi badge sitasi yang bisa diklik.
  - Di bawah jawaban: **panel Sumber** — kartu per sitasi: judul dokumen, `BAB › Pasal › Ayat`, cuplikan; klik → dialog teks chunk lengkap.
  - Tombol 👍/👎 + salin jawaban.
  - Indikator mengetik saat streaming; tombol "Hentikan" (abort fetch).
  - Empty state: contoh pertanyaan (mis. "Bagaimana prosedur pengajuan cuti akademik?", "Berapa batas masa studi D4?", "Apa sanksi pelanggaran kode etik mahasiswa?").
- **Input bawah**: textarea auto-grow, Enter kirim, Shift+Enter baris baru, maks 1000 karakter.
- Disclaimer kecil: "Jawaban dihasilkan AI berdasarkan dokumen resmi. Verifikasi ke bagian akademik untuk keputusan penting."

## 4. Admin Dashboard (Proposal Gambar 3.6, 3.7)

`AdminLayout` dengan **sidebar navigation**: Dashboard, Dokumen, Pengguna, Log Percakapan, Evaluasi, (link ke Chat).

### 4.1 Dashboard
Kartu statistik (dokumen, chunk, pengguna, pertanyaan hari ini, rata-rata latensi, % feedback positif) + line chart pertanyaan per hari + metode chunking aktif.

### 4.2 Manajemen Dokumen
- Tabel (TanStack Table): Judul, Kategori, Tahun, Metode Chunking, Jumlah Chunk, **Status** (badge warna: uploaded/parsing/chunking/indexing = biru+spinner, ready = hijau, failed = merah + tooltip error), Aktif (switch), Diperbarui, Aksi (detail, reindex, ganti file, hapus).
- Filter: cari judul, status, kategori, metode. Paginasi server-side.
- **Dialog Unggah**: drag & drop PDF/MD (validasi tipe & 50 MB di client), judul, kategori, tahun, **pilih metode chunking** (select, default = metode aktif, beri label "(direkomendasikan)").
- Polling status `GET /admin/jobs/{id}` tiap 2 dtk selama status belum final (React Query `refetchInterval`).
- Konfirmasi sebelum hapus.

### 4.3 Detail Dokumen
Metadata + riwayat job + daftar chunk (index, heading path, n_tokens, teks terpotong, expand).

### 4.4 Manajemen Pengguna
Tabel: Nama, Email, Peran (badge), Status, Login terakhir, Aksi (edit, reset password, nonaktifkan, hapus). Dialog tambah/edit dengan validasi zod.

### 4.5 Log Percakapan
Tabel pesan (waktu, pengguna, pertanyaan, rating, latensi). Detail drawer: rewritten query, konteks ter-retrieve beserta dense rank/BM25 rank/skor RRF, jawaban, sitasi.

### 4.6 Evaluasi
- Tabel perbandingan 3 metode × 6 metrik (sorot nilai tertinggi per kolom) + skor gabungan.
- Grouped bar chart & radar chart (recharts).
- Tombol "Jalankan Evaluasi Online" (input ukuran sampel) + riwayat run.
- Pengaturan metode chunking aktif (dengan konfirmasi; mengubahnya mengganti koleksi retrieval). Metode yang belum memiliki indeks untuk dokumen aktif ditandai "belum diindeks" dan tidak dapat dipilih.

## 5. Struktur & Pola Kode
- Feature-based folder (`src/features/<feature>/{components,hooks,api.ts,types.ts}`).
- Data fetching hanya via hooks React Query; tidak ada `fetch` langsung di komponen.
- Tipe API dari `openapi-typescript` (`pnpm gen:api`), jangan tulis ulang manual.
- Komponen ≤ ± 200 baris; logika streaming di hook `useChatStream(sessionId)`.
- Aksesibilitas: label form, fokus terkelola di dialog, kontras warna AA.
