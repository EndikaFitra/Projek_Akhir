# TASK-20 · Fondasi frontend

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `src/api/schema.d.ts` | Tipe hasil `openapi-typescript` dari `docs/openapi.json` (2 552 baris) |
| `src/api/client.ts` | `request()` JSON, `ApiError` seragam, penyimpanan sesi, refresh token single-flight + retry 401, hook `onUnauthorized` |
| `src/features/auth/AuthProvider.tsx` | Bootstrap sesi dari refresh token, `signIn`/`signOut`, `landingPath()` |
| `src/features/auth/RequireAuth.tsx` | Guard `<RequireAuth roles={[...]}/>`, redirect ke `/login` atau halaman sesuai peran |
| `src/features/auth/LoginPage.tsx` | Form login react-hook-form + zod, pesan error, toast, redirect admin → `/admin` / user → `/chat` |
| `src/layouts/AdminLayout.tsx` | Sidebar responsif (Dashboard, Dokumen, Pengguna, Log Percakapan, Evaluasi), header profil + logout |
| `src/layouts/ChatLayout.tsx` | Header chat, tautan panel admin untuk admin, profil + logout |
| `src/components/ToastProvider.tsx` | Toast ringan dengan `aria-live`, auto-dismiss 5 detik |
| `src/components/` | `Card`, `Input`, `Label`, `Badge`, `FullPageLoader`, `PlaceholderPage`, `NotFoundPage` |
| `src/routes.tsx` | Rute publik `/login`, `/` redirect, chat (user+admin), admin (admin), placeholder sub-rute, 404 |
| `src/App.tsx` | QueryClient (retry 1, staleTime 30 detik) → Toast → Auth → BrowserRouter |
| `package.json` | `gen:api` dari `../docs/openapi.json`, `gen:api:live` dari server |

### Perilaku auth

- Access token di memori; refresh token di `localStorage` (`pens-rag.refresh-token`). Detail trade-off ada di PRD D12.
- Saat aplikasi dimuat dan ada refresh token, `POST /auth/refresh` dijalankan sekali; user diambil langsung dari respons rotasi.
- Request 401: `refreshSession()` dipakai bersama oleh semua pemanggil (single-flight), lalu request asli diulang satu kali. Bila refresh gagal, sesi dibersihkan, `onUnauthorized` memanggil `AuthProvider` sehingga guard mengarahkan ke `/login`.
- Login 422/401 memakai pesan `error.message` dari backend dan menampilkan toast `destructive`; URL tetap `/login`.
- `logout` mengirim refresh token (bila ada), selalu membersihkan sesi lokal, lalu menuju `/login`.

### Routing & guard

| Path | Akses | Halaman |
|---|---|---|
| `/login` | publik | Login |
| `/` | publik | Redirect ke `/admin`/`/chat`/`/login` |
| `/chat`, `/chat/:sessionId` | user, admin | Placeholder percakapan (TASK-21) |
| `/admin` | admin | Dashboard rangka (TASK-24) |
| `/admin/documents`, `/admin/documents/:documentId` | admin | Placeholder (TASK-22) |
| `/admin/users` | admin | Placeholder (TASK-23) |
| `/admin/conversations`, `/admin/evaluation` | admin | Placeholder (TASK-24/25) |
| `*` | – | 404 |

Guard menampilkan loader saat status `loading`, redirect ke `/login` bila anonim, dan mengarahkan user biasa yang membuka rute admin ke `/chat`.

## Hasil verifikasi

Dari `frontend/`:

```bash
pnpm lint           # eslint . — bersih
pnpm typecheck      # tsc -b --noEmit — bersih
pnpm format:check   # All matched files use Prettier code style!
pnpm test           # 2 file, 8 test lulus
pnpm build          # tsc -b && vite build — sukses (index 461.72 kB / gzip 143.93 kB)
```

Test:

- `src/App.test.tsx` (5): login admin → heading Dashboard + path `/admin`; login user → heading Percakapan + path `/chat`; kredensial salah → toast pesan backend dan tetap di `/login`; pengunjung anonim `/admin` → `/login`; user dengan refresh token membuka `/admin` → `/chat`.
- `src/api/client.test.ts` (3): 401 → refresh sekali → request diulang dengan token baru; refresh gagal → `ApiError`, `onUnauthorized` dipanggil, refresh token dihapus; tanpa refresh token → `null`.

## Cara menjalankan

```bash
cd frontend
pnpm install
pnpm gen:api                 # regenerasi tipe dari docs/openapi.json
pnpm dev                     # http://localhost:5173, proxy /api → localhost:8000
```

Akun: admin dari `ADMIN_EMAIL`/`ADMIN_PASSWORD`; user dibuat lewat panel admin (TASK-23) atau seed backend.

## Keterbatasan

- Verifikasi UI dilakukan lewat jsdom/unit test dan build produksi; belum ada smoke test browser/Playwright atau pemeriksaan visual.
- Halaman admin selain dashboard masih placeholder sampai TASK-22–24; chat menampilkan empty state sampai TASK-21.
- `localStorage` untuk refresh token rentan XSS; cookie httpOnly ditunda (PRD D12).
- Tipe API berasal dari `docs/openapi.json`; kontrak backend yang berubah harus diikuti `uv run python -m app.openapi_export` lalu `pnpm gen:api`.
- Toast internal belum mendukung antrean prioritas/aksi; cukup untuk error login dan notifikasi umum.
- Belum ada dark-mode toggle; token dark sudah tersedia di `index.css`.
