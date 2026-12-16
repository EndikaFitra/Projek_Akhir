# TASK-23 · Admin — Manajemen Pengguna

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

Halaman `/admin/users` terhubung ke `docs/API_SPEC.md` § 5: daftar pengguna dengan filter server-side, tambah pengguna, edit nama/peran, aktif/nonaktif, reset password, dan hapus dengan konfirmasi. Semua form memakai zod + react-hook-form.

| Area | Berkas | Isi |
|---|---|---|
| Tipe | `src/features/users/types.ts` | `UserOut`, `UserRole`, `AdminUserCreate/Update`, label peran |
| API | `src/features/users/api.ts` | List/filter, create, patch, reset password, delete |
| Hook | `src/features/users/hooks.ts` | `useUsers` dengan `placeholderData` agar paginasi tidak berkedip |
| Halaman | `src/features/users/UsersPage.tsx` | State filter/paginasi, dialog, toast, invalidasi query |
| Tabel | `components/UsersTable.tsx` | Nama, email, peran, status, login terakhir, aksi |
| Filter | `components/UsersFilters.tsx` | Cari nama/email, peran, status, reset |
| Form | `components/UserDialog.tsx` | Mode tambah (email + password) dan edit (nama + peran) |
| Reset | `components/PasswordResetDialog.tsx` | Password baru + konfirmasi |
| Paginasi | `src/components/Pagination.tsx` | Dipindah dari `features/documents/components` agar dipakai bersama |

## Perilaku penting

### Tambah pengguna

- Dialog meminta nama, email, password, dan peran (default `user`).
- Validasi zod: nama wajib (≤ 255), email valid, password 8–128 karakter. Form memakai `noValidate` agar pesan zod yang tampil, bukan validasi bawaan browser.
- `POST /admin/users` mengembalikan `201`; daftar di-invalidasi sehingga pengguna baru langsung terlihat, lalu toast “Pengguna ditambahkan”.
- Email duplikat ditolak backend (`409 EMAIL_EXISTS`) dan ditampilkan sebagai toast.

### Edit, status, reset, hapus

- Edit memakai `PATCH /admin/users/{id}` dengan `{full_name, role}`; email hanya ditampilkan (tidak dapat diubah) karena kontrak PATCH tidak menerimanya.
- Switch status memanggil PATCH `{is_active}`; backend juga mencabut refresh token saat menonaktifkan. Switch dinonaktifkan selama request.
- Reset password memakai `POST /admin/users/{id}/reset-password`, memvalidasi kecocokan konfirmasi di client, dan memberi tahu bahwa semua sesi pengguna dikeluarkan.
- Hapus selalu lewat `ConfirmDialog`; setelah sukses daftar di-invalidasi, halaman mundur bila baris terakhir di halaman itu terhapus.
- Backend menolak admin mengubah peran/menonaktifkan/menghapus dirinya (`400 CANNOT_MODIFY_SELF`); UI menampilkan pesan galat tersebut sebagai toast (tidak menyembunyikan aksi berdasarkan identitas karena halaman tidak membaca sesi aktif).
- Semua galat API memakai `message` dari `ApiError`.

### Filter dan paginasi

- Pencarian nama/email di-debounce 300 ms; filter peran dan status dikirim ke server (`q`, `role`, `is_active`, `page`, `size`).
- Mengubah filter mengembalikan halaman ke 1; total/rentang diambil dari respons `Page`.

## Hasil verifikasi

Dari `frontend/`:

```bash
pnpm lint           # eslint . — bersih
pnpm typecheck      # tsc -b --noEmit — bersih
pnpm format:check   # All matched files use Prettier code style!
pnpm test           # 7 file, 21 test lulus
pnpm build          # tsc -b && vite build — sukses
```

Test baru `src/features/users/UsersPage.test.tsx` (5):

- Tambah pengguna: form valid → `POST` sekali, baris baru muncul, toast.
- Validasi zod: email tidak valid + password pendek + nama kosong menampilkan tiga pesan dan tidak memanggil `POST`.
- Reset password: konfirmasi berbeda ditolak di client; setelah cocok `POST .../reset-password` menerima `{new_password}` dan toast muncul.
- Edit: `PATCH` mengirim nama baru, tabel menampilkan nama baru.
- Hapus: dialog konfirmasi muncul lebih dulu; setelah dikonfirmasi `DELETE` sekali dan baris hilang.

Build `index-*.js` 746 kB (gzip 225 kB); peringatan chunk > 500 kB masih sama.

## Cara menjalankan

```bash
docker compose up -d postgres chroma
cd backend && uv run alembic upgrade head && uv run fastapi dev app/main.py
cd frontend && pnpm dev
```

Login sebagai admin, buka `/admin/users`. Akun admin awal berasal dari `ADMIN_EMAIL`/`ADMIN_PASSWORD` (di-seed saat startup).

## Keterbatasan

- Tidak ada pencarian/filter khusus “login terakhir” atau sorting kolom; urutan mengikuti repository.
- Peran hanya `admin`/`user`; belum ada peran lain atau izin granular.
- Email tidak dapat diubah lewat UI karena API belum menyediakannya.
- Aksi terhadap akun sendiri dipercayakan ke validasi backend (pesan galat muncul sebagai toast), bukan dinonaktifkan di UI.
- Belum ada unduh daftar pengguna atau aksi massal.
- Belum ada uji browser/Playwright; verifikasi lewat jsdom, typecheck, dan build produksi.
