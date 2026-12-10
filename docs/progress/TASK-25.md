# TASK-25 · Admin — Halaman Evaluasi

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03
**Verifikasi data run final:** 2026-12-10 (lihat bawah).

## Ringkasan

Halaman `/admin/evaluation` menampilkan perbandingan metode chunking dari run evaluasi tersimpan: matriks 3 metode × 6 metrik dengan sorotan nilai terbaik, skor gabungan, grouped bar chart, radar chart, riwayat run dengan filter tipe, impor run offline, evaluasi online, dan pengaturan metode chunking aktif.

| Area | Berkas | Isi |
|---|---|---|
| Tipe & normalisasi | `features/evaluation/types.ts` | Tipe dari `schema.d.ts`, definisi 6 metrik + alias RAGAS, `normalizeSummary`, skor terbaik/gabungan |
| API | `features/evaluation/api.ts` | List run (filter `run_type`, paginasi), detail, impor (`POST /import`), online (`POST /online`) |
| Hook | `features/evaluation/hooks.ts` | `useEvaluationRuns` (poll 3 dtk saat ada run aktif), `useEvaluationDetail` (poll saat pending/running) |
| Halaman | `features/evaluation/EvaluationPage.tsx` | Pemilihan run, kartu hasil, aksi, riwayat, status galat/kosong |
| Matriks | `components/EvaluationMatrix.tsx` | 3 × 6, sorotan hijau nilai terbaik per kolom, skor gabungan, metrik tambahan bila ada |
| Grafik | `components/MetricCharts.tsx` | Recharts grouped bar + radar, ringkasan `sr-only` untuk uji/aksesibilitas |
| Riwayat | `components/RunHistory.tsx` | Run key, tipe, metode, status, waktu, tombol lihat; baris terpilih disorot |
| Metode aktif | `components/ActiveMethodCard.tsx` | Baca `GET /admin/settings`, ubah lewat `PATCH` setelah konfirmasi |
| Impor | `components/ImportRunDialog.tsx` | Input `run_key` dengan zod (`^[\w.-]+$`), toast hasil |
| Online | `components/OnlineEvaluationDialog.tsx` | Ukuran sampel 1–100 dengan zod, memanggil `POST /admin/evaluations/online` |

## Perilaku penting

### Pemilihan run

- Daftar run diambil dari `GET /admin/evaluations` (halaman 20, terbaru dulu). Tanpa pilihan manual, halaman memilih run **offline completed terbaru**; bila tidak ada, run completed terbaru, lalu item pertama.
- Run berstatus `pending`/`running` dipoll tiap 3 detik (daftar dan detail) sampai selesai.
- Mengimpor atau memulai evaluasi online langsung memilih run tersebut dan menginvalidasi query daftar/detail.

### Matriks dan grafik

- `summary` dinormalisasi dari `{method: {metric: score}}`; nama metrik RAGAS dipetakan ke 6 metrik kanonik: `context_precision`, `context_recall`, `faithfulness`, `answer_relevancy` (alias `response_relevancy`), `answer_correctness`, `answer_similarity` (alias `semantic_similarity`).
- Nilai terbaik per kolom disorot (hijau) dan diberi teks `sr-only` “(terbaik)”; skor gabungan = rata-rata tak berbobot metrik yang tersedia, 4 desimal.
- Metrik tambahan di luar 6 metrik kanonik tetap ditampilkan sebagai kolom ekstra agar tidak menyembunyikan data.
- Run gagal (`summary.error`) menampilkan kartu galat, bukan matriks kosong.
- Grafik memakai data yang sama; `data-testid` + daftar `sr-only` agar jsdom dapat memverifikasi nilai tanpa mengandalkan SVG.

### Aksi admin

- **Impor run offline:** hanya nama folder (`artifacts/experiments/<run_key>`), zod menolak path (`../evil`) sebelum request. Pesan galat API diteruskan sebagai toast.
- **Evaluasi online:** ukuran sampel 1–100 divalidasi zod (bilangan bulat), respons 202 langsung memilih run pending.
- **Metode aktif:** memilih metode lain membuka `ConfirmDialog`; konfirmasi mengirim `PATCH /admin/settings`, memperbarui cache, dan menginvalidasi query dokumen (kartu metode di halaman lain ikut segar). Metode dikembalikan ke nilai server bila request gagal.

## Hasil verifikasi

Dari `frontend/`:

```bash
pnpm lint           # eslint . — bersih
pnpm typecheck      # tsc -b --noEmit — bersih
pnpm format:check   # All matched files use Prettier code style!
pnpm test           # 10 file, 29 test lulus
pnpm build          # tsc -b && vite build — sukses
```

Test baru `features/evaluation/EvaluationPage.test.tsx` (5):

- Matriks 3×6: tujuh sel bertanda `data-best` berisi nilai terbaik per metrik + skor gabungan `0.813`, grafik dan ringkasan `sr-only` tampil, judge model terbaca.
- Evaluasi online: sampel `10` dikirim sebagai `{sample_size: 10}`, toast muncul, halaman berpindah ke run pending dan menampilkan status berjalan.
- Impor: `../evil` ditolak zod tanpa memanggil API; `2026-12-03_final` mengirim `{run_key}` dan toast sukses.
- Metode aktif: memilih `semantic` memunculkan konfirmasi, `PATCH` mengirim `{active_chunking_method: "semantic"}`, toast konfirmasi.
- Filter tipe `offline` menghilangkan run online dari riwayat.

Build `index-*.js` 1.198 kB (gzip 351 kB) karena Recharts; peringatan chunk > 500 kB tetap ada.

## Cara menjalankan

```bash
docker compose up -d postgres chroma
cd backend && uv run alembic upgrade head && uv run fastapi dev app/main.py
cd frontend && pnpm dev
```

Login admin → `/admin/evaluation`. Impor run memerlukan folder di `backend/artifacts/experiments/<run_key>/` berisi `summary.json` (atau `summary.csv`); lihat `docs/progress/TASK-18.md` untuk formatnya.

## Keterbatasan

- ~~**Verifikasi AC "data run final sama dengan `summary.md`" belum dapat dilakukan**~~ —
  **sudah diverifikasi 2026-12-10.** Run `test-2026-12-09` diimpor lewat
  `POST /api/v1/admin/evaluations/import` dan halaman menampilkan angka yang identik
  dengan `docs/results/summary.md`:

  | Metode | CtxPrec | CtxRec | Faith | AnsRel | AnsCorr | SemSim | Gabungan |
  |---|---:|---:|---:|---:|---:|---:|---:|
  | Recursive | 0,806 | 0,811 | 0,745 | 0,824 | 0,580 | 0,783 | 0,758 |
  | Hierarchical | 0,750 | 0,731 | **0,859** | 0,732 | 0,557 | 0,775 | 0,734 |
  | Semantic | 0,776 | 0,731 | 0,736 | 0,752 | 0,548 | 0,776 | 0,720 |

  Sorotan "(terbaik)" muncul pada sel yang sama seperti di laporan; `mrr`, `hit_at_5`,
  dan `refusal_rate` juga tampil sebagai kolom tambahan. Screenshot terbaru:
  `docs/screenshots/06-admin-evaluation.png`.
- Evaluasi online hanya menyimpan Faithfulness & Answer Relevancy (sesuai `docs/EVALUATION.md` § 7); matriks untuk run online karena itu hanya berisi satu metode dan dua kolom terisi.
- Tidak ada penghapusan run, ekspor CSV, atau perbandingan dua run bersamaan; pemilihan run bersifat tunggal.
- Grafik memakai data ringkasan saja; belum ada boxplot/error bar per pertanyaan atau uji Friedman/Wilcoxon di UI (masih di `eval/run`).
- Recharts masuk ke bundel utama; halaman admin belum di-`lazy()`.
- Belum ada uji browser/Playwright; verifikasi lewat jsdom, typecheck, dan build produksi.
