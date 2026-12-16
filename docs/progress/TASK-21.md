# TASK-21 · User Chat Interface

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

Antarmuka chat dua kolom sesuai `docs/FRONTEND_SPEC.md` § 3: sidebar riwayat sesi + area percakapan dengan streaming SSE, markdown, sitasi, feedback, dan input yang dapat dihentikan.

| Area | Berkas | Isi |
|---|---|---|
| Data & SSE | `src/features/chat/api.ts` | `listSessions`, `createSession`, `getSession`, `renameSession`, `deleteSession`, `sendFeedback`, dan `streamMessage` (POST SSE dengan `Authorization`) |
| SSE abort + retry | `src/features/chat/hooks/useChatStream.ts` | `AbortController` per jawaban, cleanup saat unmount, hasil `{aborted}` |
| Tipe chat | `src/features/chat/types.ts` | `Citation`, `ChatMessage`, `toChatMessages` (status `streaming` dari server dimuat sebagai `stopped`) |
| Sidebar | `components/SessionSidebar.tsx` | "Percakapan Baru", daftar sesi + waktu relatif, rename/hapus, profil, logout, tautan Panel Admin |
| Dialog sesi | `components/SessionDialogs.tsx` | Dialog rename (validasi judul) dan konfirmasi hapus |
| Thread | `components/ChatThread.tsx` | Daftar pesan, auto-scroll yang menghormati posisi baca, satu dialog sitasi bersama |
| Bubble | `components/MessageBubble.tsx` | Bubble user/assisten, indikator mengetik, status error/stopped, 👍/👎, salin |
| Markdown | `components/MarkdownAnswer.tsx` | `react-markdown` + `remark-gfm`, penanda `[n]` menjadi tombol sitasi |
| Sitasi | `components/CitationPanel.tsx`, `components/CitationDialog.tsx` | Kartu sumber dan dialog cuplikan + lokasi `BAB › Pasal › Ayat` |
| Input | `components/ChatInput.tsx` | Textarea auto-grow, Enter kirim, Shift+Enter baris baru, batas 1 000 karakter, tombol Hentikan |
| Empty state | `components/EmptyState.tsx` | Tiga contoh pertanyaan yang langsung mengirim |
| Layout | `src/layouts/ChatLayout.tsx` | Sidebar tetap di desktop, off-canvas + tombol menu di mobile, disclaimer di bawah |
| Halaman | `src/features/chat/ChatPage.tsx` | Sesi dari URL, pembuatan sesi saat pertanyaan pertama, streaming, feedback, penanganan 404 |

## Perilaku penting

### Streaming

- `POST /chat/sessions/{id}/messages` dibaca via `@microsoft/fetch-event-source` agar header `Authorization` ikut terkirim (EventSource bawaan tidak bisa).
- Urutan event: `start` (id pesan asisten) → `token`* → `citations` → `done`, atau `error`.
- Token diakumulasi ke bubble asisten; id optimistis `local-*` diganti id server saat `start` sehingga feedback tersedia setelah selesai.
- 401 pada `onopen` memicu `/auth/refresh` sekali lalu POST diulang **sekali**; kegagalan refresh membersihkan sesi dan memanggil guard.
- Tombol "Hentikan" meng-abort request; sebagian jawaban tetap tampil dengan status "Jawaban dihentikan". Baris `streaming` yang ditemukan saat memuat sesi juga dipetakan ke `stopped` agar tidak berputar selamanya.
- Stream yang tertutup tanpa `done`/`error` ditandai gagal dengan pesan koneksi terputus.

### Sesi

- `/chat` adalah sesi baru yang belum disimpan; sesi dibuat saat pertanyaan pertama dikirim, lalu URL diganti `/chat/{id}` tanpa reload.
- Judul sesi diisi backend dari pertanyaan pertama (60 karakter) dan dapat diganti lewat dialog rename.
- Hapus memakai konfirmasi; menghapus sesi aktif mengarahkan kembali ke `/chat`.
- Setelah setiap jawaban, query `chat/sessions` dan detail sesi di-invalidate agar riwayat dan judul sinkron.

### Sitasi

- `[1]` pada markdown diubah menjadi tautan internal `#citation-1`, lalu dirender sebagai tombol `Lihat sumber 1` (label aksesibel).
- Klik badge atau kartu panel membuka satu dialog berisi judul dokumen, lokasi, dan `snippet`. Sesuai PRD D13, dialog menampilkan cuplikan 200 karakter yang tersedia, bukan chunk utuh (kontrak API belum menyediakan teks penuh).
- Jawaban menyimpan sitasi dari event `citations`; saat sesi dimuat ulang sitasi berasal dari `messages[].citations`.

### Feedback & aksesibilitas

- 👍/👎 hanya muncul untuk jawaban selesai dengan id server; pilihan aktif ditandai `aria-pressed`, satu request per klik, error memunculkan toast.
- Textarea punya label `Pertanyaan`, dialog memakai `DialogTitle`/`DialogDescription` Radix, tombol ikon punya `aria-label`, indikator mengetik `role="status"`.

## Hasil verifikasi

Dari `frontend/`:

```bash
pnpm lint           # eslint . — bersih
pnpm typecheck      # tsc -b --noEmit — bersih
pnpm format:check   # All matched files use Prettier code style!
pnpm test           # 5 file, 14 test lulus
pnpm build          # tsc -b && vite build — sukses
```

Test baru:

- `ChatPage.test.tsx` (1): MSW mengirim stream `start` → dua `token` → `citations` → `done`; teks jawaban terakumulasi, payload pertanyaan benar, badge sitasi dan tombol feedback muncul.
- `components/ChatThread.test.tsx` (3): badge `[1]` membuka dialog berisi judul/lokasi/cuplikan; kartu panel membuka dialog; klik 👍 memanggil `onFeedback('msg-1', 1)`.
- `components/ChatInput.test.tsx` (2): Enter mengirim dan Shift+Enter tidak; tombol Hentikan muncul saat streaming.
- `App.test.tsx` (5) dan `api/client.test.ts` (3) tetap lulus setelah rute `/chat` memakai layout baru.

Build menghasilkan `index-*.js` 695 kB (gzip 214 kB); Vite memberi peringatan chunk > 500 kB. Belum dipecah karena `react-markdown`/`remark-gfm` dipakai langsung oleh halaman chat.

## Cara menjalankan

```bash
# backend (butuh DB + Chroma + LLM_API_KEY untuk jawaban nyata)
cd backend && uv run fastapi dev app/main.py

# frontend
cd frontend && pnpm dev   # http://localhost:5173, proxy /api → localhost:8000
```

Login sebagai user, buka `/chat`, kirim pertanyaan. Tanpa `LLM_API_KEY`, stream akan berakhir dengan event `error` (`LLM_UNAVAILABLE`/`LLM_ERROR`) dan bubble menampilkan pesan gagal — perilaku ini sudah ditangani UI.

## Keterbatasan

- Dialog sitasi menampilkan `snippet` (PRD D13), bukan teks chunk penuh.
- Daftar sesi mengambil 50 sesi terbaru tanpa paginasi/“muat lebih banyak”.
- Abort di sisi klien tidak menutup baris asisten di backend secara eksplisit; saat dimuat ulang baris tersebut tampil sebagai "Jawaban dihentikan". Perbaikan status di server dapat ditambahkan bila diperlukan.
- Belum ada tombol "coba lagi" per jawaban gagal; pengguna mengirim ulang pertanyaan.
- Auto-scroll memakai `scrollTop`; belum ada virtualisasi untuk sesi sangat panjang.
- Belum ada uji browser/Playwright; verifikasi lewat jsdom dan build produksi.
