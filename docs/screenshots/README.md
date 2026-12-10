# Screenshot UI

Tangkapan layar aplikasi untuk lampiran buku Proyek Akhir. Diambil dari build
development (`frontend` di `http://localhost:5173`, `backend` di `http://localhost:8080`)
dengan korpus penuh terimpor (263 dokumen, 4.823 chunk, metode aktif `hierarchical`),
viewport 1440×900 @2× DPR sehingga gambar beresolusi 2880×1800.

| Berkas | Layar | Isi yang ditunjukkan |
|---|---|---|
| `01-login.png` | `/login` | Form masuk dengan email & password, tautan ke bantuan |
| `02-admin-dashboard.png` | `/admin` | Kartu statistik (dokumen, chunk, pengguna, pertanyaan hari ini, latensi, feedback) + grafik pertanyaan 7 hari |
| `03-admin-documents.png` | `/admin/documents` | Tabel dokumen: judul, kategori, tahun, metode chunking, jumlah chunk, status ingestion, aksi |
| `04-admin-users.png` | `/admin/users` | Manajemen pengguna: daftar akun, peran, status aktif, reset password |
| `05-admin-conversations.png` | `/admin/conversations` | Log percakapan pengguna beserta rating feedback |
| `06-admin-evaluation.png` | `/admin/evaluation` | Perbandingan metode chunking: tabel 3×6 metrik, bar & radar chart, pemilih metode aktif, impor run offline, evaluasi online |
| `07-admin-document-detail.png` | `/admin/documents/{id}` | Detail dokumen (halaman penuh): metadata, progres ingestion, daftar chunk |
| `08-chat-empty.png` | `/chat` | Keadaan awal chat: sapaan, contoh pertanyaan, kotak input |
| `09-chat-streaming.png` | `/chat` | Jawaban sedang di-stream (indikator proses) |
| `10-chat-answer.png` | `/chat` | Jawaban lengkap dengan penanda sitasi `[n]` dan panel sumber |
| `11-chat-citation.png` | `/chat` | Panel cuplikan sumber setelah sitasi diklik: judul dokumen, heading, ID chunk |

## Cara mengambil ulang

```bash
# 1. Infrastruktur + backend + frontend
docker compose up -d postgres chroma
cd backend && uv run alembic upgrade head && uv run fastapi run app/main.py --port 8080
cd frontend && pnpm dev            # proxy /api diarahkan ke :8080

# 2. Korpus + akun demo
cd backend && uv run python -m app.scripts.import_corpus --method hierarchical
#    admin dibuat otomatis dari ADMIN_EMAIL/ADMIN_PASSWORD saat startup
#    user demo: mahasiswa.demo@pens.ac.id / demo-mahasiswa-2026

# 3. Tangkap layar (Playwright, Chromium sistem)
python /tmp/opencode/pw/shots.py docs/screenshots
```

Skrip memakai `google-chrome-stable`; sesuaikan `executable_path` bila memakai
Chromium bawaan Playwright. Halaman evaluasi hanya menampilkan data setelah run
offline diimpor (`POST /api/v1/admin/evaluations/import`, `run_key` = nama
direktori di `artifacts/experiments/`).
