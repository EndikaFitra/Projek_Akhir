# Desain: Indikator Waktu Latensi & Pemrosesan Chat

**Tanggal:** 2026-12-10  
**Branch:** `feat/chat-latency-indicator` (bercabang dari `feat/TASK-05-semantic`)  
**Ukuran perubahan:** Perubahan kecil (frontend-only)

---

## 1. Tujuan & Alasan

Membuat antarmuka chat lebih informatif dengan menampilkan berapa lama sistem bekerja memproses setiap pertanyaan — baik saat sistem sedang memproses (menunggu & menyusun jawaban) maupun setelah jawaban selesai — sekaligus menyediakan rincian tahap RAG saat diklik (berguna untuk transparansi ke pengguna maupun saat demo Proyek Akhir).

## 2. Goals, Non-Goals, dan Anti-Goals

### Goals
- Menampilkan penghitung waktu berjalan (*live timer*) selama pesan asisten berstatus `streaming`.
- Menyimpan dan menampilkan `latency_ms` resmi dari server (`retrieval`, `generation`, `total`) pada setiap pesan asisten yang selesai, baik dari event SSE `done` maupun saat riwayat sesi dimuat ulang (`GET /api/v1/chat/sessions/{id}`).
- Menyediakan rincian tahap pemrosesan yang dapat dibuka/tutup ketika label waktu diklik.
- Menampilkan rincian tahap yang sama di drawer detail percakapan Admin (`ConversationDrawer`) bila datanya tersedia *(keputusan agen)*.

### Non-Goals
- Tidak mengubah backend, skema database, kontrak SSE/REST API, OpenAPI, maupun pipeline eksperimen di `backend/rag/`.
- Tidak menampilkan *chain-of-thought* atau teks berpikir internal LLM.
- Tidak menambahkan event tahap real-time baru dari server.

### Anti-Goals
- Jangan memenuhi area chat dengan angka teknis secara default — tampilan awal tetap ringkas, rincian hanya muncul saat diklik.
- Jangan membuat teks bergeser saat timer berjalan (wajib `tabular-nums`).
- Jangan menampilkan angka durasi palsu jika pesan gagal/dihentikan atau pesan lama tidak memiliki `latency_ms`.

## 3. Batasan (Constraints)

- Bekerja di branch baru `feat/chat-latency-indicator` (dari `feat/TASK-05-semantic`, karena `main` masih di commit korpus lama).
- Frontend-only: React + TypeScript (`strict`, tanpa `any`), TailwindCSS, ikon `lucide-react` yang sudah terpasang — tanpa menambah dependency baru.
- Semua teks UI berbahasa Indonesia (`docs/CONVENTIONS.md`, `AGENTS.md`).
- Komponen tetap ringkas (≤ ±200 baris per komponen sesuai `docs/FRONTEND_SPEC.md` § 5).
- Quality gate frontend (`pnpm lint`, `pnpm typecheck`, `pnpm test`) wajib lulus.

## 4. Pendekatan yang Dipertimbangkan (Approaches)

### Pendekatan A — Frontend-only memakai `latency_ms` yang sudah ada *(Dipilih)*
- Memanfaatkan `latency_ms` (`retrieval`, `generation`, `total`) yang sudah dihitung backend, disimpan ke kolom `messages.latency_ms`, dikirim di SSE event `done`, dan dikembalikan oleh `GET /chat/sessions/{id}`.
- Frontend menambahkan timer lokal saat streaming, lalu menggantinya dengan `latency_ms` resmi dari server saat `done`. Untuk pertanyaan lanjutan (multi-turn) yang memiliki `rewritten_query`, selisih `total - (retrieval + generation)` (bila ≥ 50 ms) ditampilkan sebagai estimasi durasi penulisan ulang pertanyaan.
- **Trade-off:** Nol risiko menyentuh pipeline RAG, tes eksperimen, atau kontrak API; langsung bekerja untuk riwayat chat lama. Kekurangannya: durasi *query rewriting* pada chat multi-turn berupa estimasi selisih dan *time to first token* (TTFT) tidak tersimpan permanen di DB.

### Pendekatan B — Frontend + perluasan `latency_ms` di backend (`rewrite` & `ttft`) *(Ditolak)*
- Menambah pengukuran `rewrite` dan `ttft` di `backend/rag/pipeline.py` (tersimpan di kolom `jsonb` yang sama tanpa migrasi DB), disertai penyesuaian `API_SPEC.md` dan `test_pipeline.py`.
- **Trade-off:** Angka `rewrite` dan waktu tunggu token pertama tercatat persis di backend/DB, tetapi menyentuh modul inti `rag/pipeline.py` dan tetap butuh fallback di frontend untuk chat lama yang tidak punya kunci baru.

**Alasan memilih Pendekatan A:** Memenuhi tujuan informatif secara penuh dengan lingkup perubahan yang bersih dan tanpa menyentuh inti pipeline eksperimen yang sudah final.

## 5. Spesifikasi Perilaku & Tampilan

### Diputuskan bersama pengguna
- **Model tampilan (Opsi 2):** timer berjalan saat memproses + label ringkas total waktu setelah selesai yang bisa diklik untuk melihat rincian tahap.
- **Pendekatan A:** frontend-only memakai `latency_ms` yang sudah ada.
- **Branch baru:** seluruh perubahan dikerjakan di branch baru `feat/chat-latency-indicator`.

### Keputusan default agen *(dapat dikoreksi sebelum lanjut ke rencana implementasi)*
1. **Format durasi (`formatLatency`):**
   - `< 1000 ms` → `210 ms`
   - `1000 ms` – `< 60.000 ms` → `3,6 dtk` (1 desimal, locale `id-ID`)
   - `>= 60.000 ms` → `1 mnt 4,2 dtk`
   - Semua tampilan angka memakai kelas `tabular-nums`.
2. **Saat memproses (`status === 'streaming'`):**
   - Sebelum token pertama tiba (`content.length === 0`): menggantikan animasi tiga titik polos dengan indikator timer berjalan `Memproses… 1,8 dtk` (diperbarui tiap 100 ms berdasarkan `performance.now()`).
   - Setelah token mulai mengalir (`content.length > 0`): kursor berkedip tetap ada, dan di bawah bubble tampil indikator ringan `Menyusun jawaban… 2,4 dtk` sampai `done` / `error` / `stopped`.
3. **Setelah selesai (`status === 'complete'`):**
   - Di baris aksi bawah bubble (sejajar tombol 👍, 👎, Salin), bila `latency_ms.total` tersedia:
     - Jika ada rincian tahap (`retrieval` atau `generation`), tampil sebagai tombol ringkas `⏱ 3,6 dtk` dengan ikon chevron dan atribut `aria-expanded`.
     - Jika hanya ada `total` tanpa rincian tahap, tampil sebagai label statis `⏱ 120 ms` (bukan tombol toggle kosong).
   - Saat tombol diklik, terbuka panel rincian ringkas tepat di bawah baris aksi:
     - `Penulisan ulang query` *(hanya muncul bila `rewritten_query` ada dan selisih `total - (retrieval + generation) >= 50 ms`)*
     - `Pencarian dokumen` (`retrieval`, jika ada)
     - `Penyusunan jawaban` (`generation`, jika ada)
     - `Total` (`total`)
4. **Saat `stopped` atau `error`:** tidak menampilkan badge latensi server (tetap memakai badge `Jawaban dihentikan` atau pesan error seperti saat ini) agar konsisten setelah halaman dimuat ulang.
5. **Halaman Admin (`ConversationDrawer`):** tetap mempertahankan badge `Latensi {total} ms` yang ada, dan menambahkan rincian ringkas (`Pencarian … · Generasi …`) bila `retrieval`/`generation` tersedia.

```text
Saat memproses (content kosong):
  [Bot]  ⏱ Memproses… 1,8 dtk

Saat streaming (token masuk):
  [Bot]  Berdasarkan Pasal 25 ayat (2) [1], cuti akademik...▌
         ⏱ Menyusun jawaban… 2,4 dtk

Setelah selesai (default):
  [Bot]  Berdasarkan Pasal 25 ayat (2) [1], cuti akademik...
         [Panel Sumber ...]
         👍  👎  📋   ·  ⏱ 3,6 dtk ▾

Setelah diklik:
         ┌──────────────────────────────────┐
         │ Pencarian dokumen        210 ms  │
         │ Penyusunan jawaban       3,4 dtk │
         │ Total                    3,6 dtk │
         └──────────────────────────────────┘
```

## 6. Diserahkan ke Implementer (Left to the Builder)

- Pemetaan & validasi runtime `latency_ms` (`unknown` → `MessageLatency | null`) dan `rewritten_query` di `frontend/src/features/chat/types.ts` serta penerusan `payload.latencyMs` di `ChatPage.tsx` (`onDone`).
- Ekstraksi komponen kecil terpisah (mis. `LatencyIndicator.tsx`) dan hook timer ringan (mis. `useElapsedMs.ts`) agar `MessageBubble.tsx` tetap ringkas dan bebas memory leak saat unmount.
- Penyusunan helper `formatLatency` yang bisa dipakai bersama antara fitur `chat` dan `conversations` (Admin).
- Penambahan unit & component test di Vitest untuk formatter, tampilan live timer, toggle rincian tahap, riwayat chat yang dimuat dari API, serta tampilan rincian di `ConversationDrawer`.
