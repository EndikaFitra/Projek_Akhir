# TASK-24 · Admin — Dashboard & Log Percakapan

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

Dashboard admin sekarang memakai `GET /admin/stats` dan `/admin/settings`, menampilkan enam kartu statistik, grafik pertanyaan tujuh hari, dan metode chunking aktif. Halaman `/admin/conversations` menampilkan log pesan dengan filter pengguna/tanggal/rating serta drawer detail berisi pertanyaan, jawaban, dan konteks retrieval lengkap dengan skor dense/BM25/RRF.

| Area | Berkas | Isi |
|---|---|---|
| API bersama | `src/api/admin.ts` | `getActiveChunkingMethod`, `updateActiveChunkingMethod` (dipindah dari `features/documents/api.ts`) |
| Dashboard | `features/dashboard/AdminDashboardPage.tsx` | Kartu, grafik, badge metode aktif, status muat/galat |
| Statistik | `features/dashboard/api.ts`, `hooks.ts`, `components/StatsCards.tsx` | `AdminStats`, kartu dokumen/chunk/pengguna/pertanyaan/latensi/feedback |
| Grafik | `features/dashboard/components/QuestionsChart.tsx` | Recharts line chart + ringkasan `sr-only` untuk aksesibilitas/uji |
| Log API | `features/conversations/api.ts`, `hooks.ts`, `types.ts` | List filter + detail; tipe dari `schema.d.ts` |
| Halaman log | `features/conversations/ConversationsPage.tsx` | Filter, paginasi, tabel, drawer |
| Tabel | `components/ConversationsTable.tsx` | Waktu, pengguna, peran, pesan + metode, rating, latensi, aksi |
| Filter | `components/ConversationFilters.tsx` | Email pengguna, rating, rentang tanggal, reset |
| Drawer | `components/ConversationDrawer.tsx` | Panel kanan: metadata, pertanyaan, rewritten query, jawaban, konteks + skor |

## Perilaku penting

### Dashboard

- Enam kartu: dokumen aktif, chunk terindeks, pengguna, pertanyaan hari ini, rata-rata latensi (`ms` dibulatkan), dan rasio feedback positif (`%`). Nilai `null` ditampilkan `—`.
- Angka diformat `Intl.NumberFormat('id-ID')`.
- Grafik memakai `questions_per_day` (7 hari UTC) dari API; label sumbu `dd/MM`, tooltip memakai nama hari/bulan Indonesia. Daftar ringkasan `sr-only` memuat “tanggal: N pertanyaan” sehingga data tetap terbaca pembaca layar dan dapat diuji di jsdom.
- Badge “Metode aktif” memakai query `/admin/settings` dengan `staleTime` 5 menit, dibagi dengan halaman dokumen.
- Saat memuat ditampilkan enam skeleton; galat menampilkan pesan + tombol coba lagi.

### Log percakapan

- `GET /admin/conversations` mengirim `user`, `date_from`, `date_to`, `rating` (`1`/`-1`), `page`, `size`; email di-debounce 300 ms dan perubahan filter mengembalikan halaman ke 1.
- Tabel menampilkan pesan user maupun asisten (sesuai respons API), rating 👍/👎, latensi total dari `latency_ms.total`, dan metode chunking.
- Tombol detail membuka drawer (Dialog Radix yang diposisikan di kanan, lebar maksimal 2xl, scroll internal). Drawer memanggil `GET /admin/conversations/{id}` sehingga pesan user menampilkan jawaban pasangannya dan sebaliknya.
- Drawer memuat: badge peran/metode/model/latensi/rating, pertanyaan, `rewritten_query` bila berbeda, jawaban, dan setiap konteks dengan `Peringkat`, `chunk_id`, `Dense`, `BM25`, `RRF` (4 desimal), cuplikan 4 baris, serta `<details>` teks penuh.
- Galat detail menampilkan tombol coba lagi tanpa menutup drawer.

## Hasil verifikasi

Dari `frontend/`:

```bash
pnpm lint           # eslint . — bersih
pnpm typecheck      # tsc -b --noEmit — bersih
pnpm format:check   # All matched files use Prettier code style!
pnpm test           # 9 file, 24 test lulus
pnpm build          # tsc -b && vite build — sukses
```

Test baru:

- `features/dashboard/AdminDashboardPage.test.tsx` (1): MSW mengembalikan statistik; enam nilai kartu, badge metode aktif, wadah grafik, dan tujuh baris ringkasan grafik tampil.
- `features/conversations/ConversationsPage.test.tsx` (2): klik detail membuka drawer berisi pertanyaan, jawaban, “Konteks terambil (1)”, label Dense/BM25/RRF dan nilai `2`, `5`, `0.0328`; memilih rating mengirim `rating=1` ke server.

`vite.config.ts` menaikkan `testTimeout` ke 15 detik karena uji integrasi MSW (streaming, dialog unggah) dapat melewati batas bawaan 5 detik saat suite berjalan paralel.

Build kini `index-*.js` 1.111 kB (gzip 331 kB) karena Recharts ikut bundel utama. Peringatan chunk > 500 kB muncul; code-splitting halaman admin ditunda sampai TASK-27.

## Cara menjalankan

```bash
docker compose up -d postgres chroma
cd backend && uv run alembic upgrade head && uv run fastapi dev app/main.py
cd frontend && pnpm dev
```

Login sebagai admin: `/admin` untuk dashboard, `/admin/conversations` untuk log. Data log muncul setelah ada percakapan user; tanpa data, tabel menampilkan keadaan kosong.

## Keterbatasan

- Grafik hanya menampilkan tujuh hari terakhir sesuai kontrak API; belum ada pemilih rentang.
- Drawer menampilkan `text_snapshot` konteks, bukan tautan ke dokumen/chunk asli (`chunk_id` hanya teks).
- Tabel menampilkan pesan user dan asisten sebagai baris terpisah; belum ada pengelompokan per sesi/turn.
- Filter tanggal memakai tanggal UTC dari backend, bukan zona waktu lokal.
- Belum ada ekspor CSV/JSON log atau tautan langsung ke sesi chat.
- Recharts masuk ke bundel utama; halaman admin belum di-`lazy()`.
- Belum ada uji browser/Playwright; verifikasi lewat jsdom, typecheck, dan build produksi.

## Tindak lanjut (2026-12-14): guard metode chunking belum terindeks

**Masalah.** `PATCH /admin/settings` hanya mengganti override runtime tanpa memeriksa ketersediaan data. Pada DB dev hanya metode `hierarchical` yang punya chunk di PostgreSQL, sehingga memilih `recursive`/`semantic` membuat chat gagal 503 `KNOWLEDGE_BASE_EMPTY` ("Belum ada dokumen aktif yang terindeks untuk metode ini"). Artefak Chroma/BM25 ketiga metode dari eksperimen tidak menolong karena pipeline produk membaca teks chunk dari PostgreSQL.

**Perubahan.**
- `GET /admin/settings` kini mengembalikan `available_methods`: metode yang punya minimal satu chunk pada dokumen aktif (`rag_pipeline.indexed_methods`, query distinct + join `documents.is_active`).
- `PATCH /admin/settings` menolak 409 `METHOD_NOT_INDEXED` bila metode tujuan tidak ada di `available_methods`, dengan `details.available_methods` agar klien bisa menampilkan pilihan yang valid. Pesan menyarankan impor korpus lebih dulu.
- `ActiveMethodCard` menonaktifkan opsi yang tidak tersedia dan memberi label "belum diindeks"; bila metode aktif saat ini tidak terindeks, muncul peringatan agar memilih metode lain atau impor korpus.
- Kontrak diperbarui di `docs/API_SPEC.md`, `docs/openapi.json`, `docs/FRONTEND_SPEC.md`, dan `frontend/src/api/schema.d.ts` (regenerasi `uv run python -m app.openapi_export` + `pnpm gen:api`).

**Verifikasi.**
- `uv run pytest tests/integration/test_admin_monitoring.py::test_settings_read_and_switch_active_method` — `available_methods` hanya memuat metode pada dokumen aktif (dokumen nonaktif diabaikan), PATCH ke metode terindeks 200, PATCH ke metode tanpa indeks 409 `METHOD_NOT_INDEXED`, nilai enum tak dikenal tetap 422.
- `pnpm vitest run src/features/evaluation/EvaluationPage.test.tsx` — opsi `Recursive (belum diindeks)` disabled, `Hierarchical`/`Semantic` enabled, alur ganti metode tetap berjalan.
- Quality gate penuh dijalankan setelah perubahan (ruff/format/mypy + pytest, lint/typecheck + vitest).

**Cara mengaktifkan metode lain.** Impor korpus untuk metode tersebut lebih dulu, misalnya `uv run python -m app.scripts.import_corpus --method all` (atau `--method recursive` / `--method semantic`), lalu pilih di halaman `/admin/evaluation`.
