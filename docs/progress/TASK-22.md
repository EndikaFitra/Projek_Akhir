# TASK-22 · Admin — Manajemen Dokumen

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

Halaman `/admin/documents` dan `/admin/documents/:id` menggantikan placeholder: tabel dokumen dengan filter server-side, dialog unggah (drag & drop + pilih metode chunking), polling job ingestion, aksi aktif/nonaktif, proses ulang, ganti file, hapus dengan konfirmasi, serta halaman detail berisi metadata, job terakhir, dan pratinjau chunk.

| Area | Berkas | Isi |
|---|---|---|
| Tipe & label | `src/features/documents/types.ts` | Tipe dari `schema.d.ts`, daftar status/metode, `isFinalJob`, `statusIsBusy`, `asChunkingMethod` |
| API | `src/features/documents/api.ts` | List/filter, upload multipart, detail, ganti file, PATCH, hapus, reindex, chunk, job, settings |
| Hooks | `src/features/documents/hooks.ts` | `useDocuments` (poll 3 dtk selama ada baris sibuk), `useDocument` (poll 2 dtk), `useJob` (poll 2 dtk sampai final), chunk + settings |
| Halaman daftar | `src/features/documents/DocumentsPage.tsx` | State filter/paginasi, dialog, banner job, toast, invalidasi query |
| Halaman detail | `src/features/documents/DocumentDetailPage.tsx` | Metadata, job terakhir, pemilih metode chunk, pratinjau chunk |
| Tabel | `components/DocumentsTable.tsx` | Kolom judul/kategori/tahun/metode/chunk/status/aktif/diperbarui/aksi; tautan detail |
| Filter | `components/DocumentsFilters.tsx` | Cari judul, status, kategori, metode, reset |
| Paginasi | `components/Pagination.tsx` | Server-side, tombol sebelumnya/berikutnya |
| Unggah | `components/UploadDialog.tsx` | Drag & drop, validasi tipe/50 MB, zod (judul/kategori/tahun/metode, default metode aktif) |
| Job | `components/JobBanner.tsx` | Progres, stage, status, galat; berhenti polling saat final |
| Aksi | `components/ReindexDialog.tsx`, `components/ReplaceFileDialog.tsx` | Pilih metode untuk reindex; unggah file pengganti |
| Detail | `components/DocumentMetaCard.tsx`, `components/JobSummaryCard.tsx`, `components/ChunkPreview.tsx` | Metadata + SHA/doc key, ringkasan job, daftar chunk dengan expand dan paginasi |
| Status | `components/DocumentStatusBadge.tsx` | Biru + spinner saat berjalan, hijau `ready`, merah `failed` dengan tooltip galat |
| Komponen umum | `src/components/ConfirmDialog.tsx`, `ui/table.tsx`, `ui/native-select.tsx`, `ui/switch.tsx` | Konfirmasi destruktif, tabel, select asli, switch aksesibel |

## Perilaku penting

### Unggah → `ready` tanpa reload

1. `UploadDialog` memvalidasi ekstensi (`.pdf`/`.md`) dan ukuran (≤ 50 MB) di client, lalu mengirim `multipart/form-data` ke `POST /admin/documents` dengan `chunking_method` (default metode aktif dari `/admin/settings`).
2. Respons `202` menyimpan `{document, job_id}`; halaman menampilkan `JobBanner` dan meng-invalidasi daftar.
3. `useJob` memanggil `GET /admin/jobs/{id}` tiap 2 detik sampai `status` = `completed`/`failed`. Saat final, `onSettled` meng-invalidasi query dokumen dan menampilkan toast.
4. Selain itu `useDocuments` mem-poll daftar tiap 3 detik selama ada baris `uploaded/parsing/chunking/indexing`, sehingga status berubah menjadi `Siap` tanpa reload maupun interaksi tambahan.

### Filter dan paginasi

- Pencarian judul dan kategori memakai debounce 300 ms; perubahan filter mengembalikan halaman ke 1.
- Semua filter dikirim ke server (`q`, `status`, `category`, `method`, `page`, `size`), bukan difilter di client.
- Total dan rentang (“1–20 dari N dokumen”) berasal dari respons `Page`.

### Aksi baris

- **Aktif** memanggil `PATCH /admin/documents/{id}` dengan `{is_active}`; switch dinonaktifkan selama request.
- **Proses ulang** membuka dialog metode lalu `POST .../reindex`.
- **Ganti file** mengunggah file baru ke `PUT .../file` (validasi client sama dengan unggah).
- **Hapus** selalu lewat `ConfirmDialog` yang menyebut judul dokumen; setelah sukses daftar dan detail di-invalidasi, dan halaman mundur bila baris terakhir di halaman itu terhapus.
- Galat API ditampilkan sebagai toast memakai `message` dari `ApiError`.

### Detail dokumen

- Metadata: kategori, tahun, metode, tipe sumber, jumlah chunk, doc key, SHA-256, sumber, pesan galat bila `failed`.
- Job terakhir: status, stage (label Indonesia), progres, waktu mulai/selesai, pesan galat.
- Pratinjau chunk: pemilih metode (default metode dokumen), 10 chunk per halaman, heading `BAB › Pasal › Ayat` atau `heading_path`, jumlah token, teks terpotong 4 baris dengan tombol “Tampilkan penuh”.
- Selama dokumen masih diproses, detail dipoll tiap 2 detik; query chunk ikut di-invalidasi saat job selesai.

## Hasil verifikasi

Dari `frontend/`:

```bash
pnpm lint           # eslint . — bersih
pnpm typecheck      # tsc -b --noEmit — bersih
pnpm format:check   # All matched files use Prettier code style!
pnpm test           # 6 file, 16 test lulus
pnpm build          # tsc -b && vite build — sukses
```

Test baru `src/features/documents/DocumentsPage.test.tsx` (2):

- Unggah file Markdown lewat dialog → `POST` multipart, job `completed`, daftar di-invalidasi dan badge berubah dari `Indexing` menjadi `Siap` tanpa reload; toast “Ingestion selesai”.
- Klik hapus membuka dialog konfirmasi; setelah dikonfirmasi `DELETE` dipanggil sekali, baris hilang, dan toast “Dokumen dihapus”.

Build menghasilkan `index-*.js` 731 kB (gzip 223 kB); peringatan chunk > 500 kB masih sama seperti TASK-21.

## Cara menjalankan

```bash
docker compose up -d postgres chroma
cd backend && uv run alembic upgrade head && uv run fastapi dev app/main.py
cd frontend && pnpm dev
```

Login sebagai admin (`ADMIN_EMAIL`/`ADMIN_PASSWORD`), buka `/admin/documents`. Tanpa `LLM_API_KEY` halaman ini tetap berfungsi (tidak memanggil LLM), tetapi ingestion memerlukan Chroma dan model embedding yang tersedia di mesin.

## Keterbatasan

- Tabel memakai komponen semantik + paginasi server-side, bukan TanStack Table (PRD D14). Sorting/column visibility belum ada.
- `JobBanner` hanya melacak job terakhir yang dipicu dari halaman; unggahan bersamaan tetap terlihat lewat polling status baris, tetapi hanya satu banner yang tampil.
- Belum ada aksi massal (pilih banyak baris, hapus/reindex sekaligus) dan belum ada unduh file sumber.
- Hapus dokumen hanya tersedia dari tabel, belum dari halaman detail.
- Ganti file dengan isi yang identik akan ditolak backend (`409 DOCUMENT_EXISTS`) dan muncul sebagai toast; UI belum menawarkan “pakai dokumen yang sudah ada”.
- Pratinjau chunk menampilkan teks chunk dari DB; metadata dense/BM25 tidak ditampilkan di sini (ada di log percakapan).
- Belum ada uji browser/Playwright; verifikasi lewat jsdom, typecheck, dan build produksi.
