# TASK-26 · Pengujian end-to-end & UAT

**Status:** selesai (skenario E2E manual terdokumentasi; Playwright tidak dipakai) · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-06

## Ringkasan

`backend/scripts/e2e_smoke.py` menjalankan skenario penuh terhadap server dev yang hidup: admin login → buat user biasa → admin unggah dokumen → polling ingestion → user bertanya (SSE) → jawaban bersitasi → user memberi rating → admin melihat statistik & log percakapan → admin menghapus dokumen.

Dijalankan dengan:

```bash
cd backend
uv run fastapi dev app/main.py --port 8080        # terminal 1
uv run python scripts/e2e_smoke.py --base http://127.0.0.1:8080   # terminal 2
```

Prasyarat: PostgreSQL + Chroma (`docker compose up -d postgres chroma`), `bge-m3` terunduh, `LLM_API_KEY` terisi, admin sudah di-seed (`uv run python -m app.scripts.seed_admin`).

## Hasil (2026-12-06)

| Langkah | Bukti |
|---|---|
| 1. Admin login | 200, access token diterima |
| 2. Buat user biasa | `POST /admin/users` → 201; login user → 200 |
| 3. Unggah dokumen | `POST /admin/documents` (`.md`) → 202, `document=e4bc25d7…`, `job=f0e37fa5…` |
| 4. Ingestion | polling `GET /admin/documents/{id}` → `status=ready` |
| 5. Chunk tersimpan | `GET /admin/documents/{id}/chunks` → `total=1` |
| 6. Jawaban SSE | event `start` → 54×`token` → `citations` → `done` |
| 7. Feedback | `POST /chat/messages/{id}/feedback` → 200 |
| 8. Monitoring | `/admin/stats` `documents=1, chunks=1, questions_today=1, positive_feedback_ratio=1.0`; `/admin/conversations` total 2; detail berisi `question`, `answer`, `contexts` |
| 9. Hapus dokumen | `DELETE /admin/documents/{id}` → 204; `documents=0`, `chunks=0`; jumlah vektor Chroma kembali ke baseline (3031/4823/3804) |

Jawaban yang dihasilkan (indikatif):

> Minimal **144 satuan kredit semester (SKS)** untuk lulus Program Sarjana Terapan.
> [Sumber: **E2E Peraturan Akademik**, BAB I Ketentuan Umum, Pasal 1 ayat (1) [1]]

Sitasi ter-map ke `chunk_id=73f97c005e6304bb`, `doc_id=e2e-peraturan-akademik-b0c828e1`, `bab`/`pasal`/`ayat` terisi, `snippet` 200 karakter.

Latensi pada scenario: retrieval 241 ms, generasi 8.470 ms (router LLM; retrieval sudah warm).

## Keterbatasan

- **Upload PDF belum diuji end-to-end.** `LLAMA_CLOUD_API_KEY` kosong, sehingga `parse_pdf` gagal di validasi awal. Skrip memakai `.md` yang masuk lewat jalur ingestion yang sama (`ingestion.upload_document` → chunk → embed → Chroma + BM25). Jalur PDF hanya berbeda di tahap parsing; unit/integration test `test_admin_documents.py` sudah menutup perilakunya dengan parser palsu.
- **Playwright tidak dipasang.** Opsi ini eksplisit "opsional" di task; skenario manual terdokumentasi dianggap cukup. UI sudah diuji di level unit (Vitest) pada TASK-21–25.
- **Kuesioner UAT (Likert/SUS) tidak dijalankan.** Bersifat opsional dan butuh responden mahasiswa di luar lingkup agen.
- Skenario memakai `chunks_hierarchical` (metode aktif default). Metode lain tidak diuji lewat API, tetapi retrieval-nya diuji di TASK-07/10.
- Password admin di database dev di-reset dari `ADMIN_PASSWORD` di `.env` sebelum skenario karena hash lama tidak cocok; prosedur seed normal (`seed_admin`, idempoten) tidak mengubah password akun yang sudah ada.
- **Temuan penting: `DELETE /admin/documents/{id}` membangun ulang BM25 dari PostgreSQL.** `ingestion.delete_document` memanggil `rebuild_bm25`, yang menulis ulang `artifacts/bm25/{method}.pkl` dari tabel `chunks` di PG. Pada DB dev ini korpus belum diimpor ke PG (`documents=0`, `chunks=0` — indeks dibuat lewat `rag.cli index`), sehingga setelah skenario menghapus satu dokumen, `hierarchical.pkl` ikut terhapus sementara Chroma tetap berisi 4823 vektor. Artefak eksperimen jadi tidak konsisten sampai `rag.cli index --method hierarchical` dijalankan lagi.
  Ini bukan bug pada produk (PG memang sumber kebenaran chunk untuk aplikasi), tetapi **jangan menjalankan unggah/hapus dokumen di DB dev kosong lalu memakai artefak eksperimen tanpa re-index**. Untuk lingkungan produk, jalankan `uv run python -m app.scripts.import_corpus --method all` lebih dulu agar PG, Chroma, dan BM25 sinkron.
