# TASK-06 — Autentikasi dan Admin

## Status
Selesai untuk fondasi admin lokal: login/logout, PBKDF2 hash, sesi opaque, RBAC, antrean review, audit, dan halaman admin. Total 19 test lulus.

## Hasil
- Migration 2: users, sessions, document_reviews.
- Password: PBKDF2-SHA256 240.000 iterasi, salt acak, kebijakan minimal 12 karakter, perbandingan constant-time.
- Sesi: token acak 256-bit, disimpan sebagai hash; kedaluwarsa 8 jam; logout mencabut; akun nonaktif ditolak.
- Login dibatasi 5 percobaan per 5 menit per username (in-memory, cocok hanya untuk localhost).
- RBAC: user biasa mendapat 403 pada seluruh endpoint admin; tanpa sesi 401.
- Tindakan review wajib catatan; menulis document_reviews dan audit_log; update dan review bersifat transaksional.
- Menerima kandidat HANYA mengubah review_status; verified_title dan applicability_status tidak berubah.

## Berkas
- [Server](<../../api/server.py>), [auth](<../../api/auth.py>), [admin](<../../api/admin.py>), [bootstrap admin](<../../api/bootstrap_admin.py>)
- [Admin UI](<../../web/admin.html>)
- [Test admin/RBAC](<../../scripts/test_admin.py>)
- [OpenAPI](<../api/openapi.json>)

## Menjalankan
```bash
python db/migrate.py
python api/bootstrap_admin.py --username admin   # cetak password sekali
python api/server.py
# buka web/admin.html lalu masuk sebagai admin
```
Buka file HTML langsung di browser; API berjalan di 127.0.0.1:8765. Server tidak menyajikan file statis.

## Validasi
- 19 test (importer, API read-only, auth/RBAC/review).
- Test memakai salinan basis data di /tmp; tidak mengubah data utama.
- Diverifikasi bahwa data/app.db tetap 330 dokumen pending dan 0 user.

## Batasan
UI belum memiliki halaman impor berkas unggahan dan aktivasi batch; impor masih via skrip CLI. Tanpa batas percobaan berbasis IP/proksi, wajib HTTPS di produksi, dan tanpa cookie HttpOnly karena autentikasi memakai header sesi di sessionStorage. Belum ada lupa-password/2FA. Review tidak menyatakan keberlakuan hukum. TASK-04 tetap ditunda; belum ada dokumen aktif.
