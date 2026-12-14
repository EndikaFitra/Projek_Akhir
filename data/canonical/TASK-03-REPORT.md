# TASK-03 — Canonical Importer

## Status
Selesai untuk importer offline dan snapshot korpus saat ini. TASK-02 tetap belum selesai; keluaran importer tidak menyatakan metadata atau aturan telah disetujui.

## Hasil
- 330 sumber berhasil diimpor, 0 quarantined.
- 36.126 canonical blocks.
- Satu JSON per DOC ID dan log [import_jobs.json](<import_jobs.json>).
- Raw text, normalized text, heading path, bbox, tabel, offset, asset reference, checksum dan provenance tersimpan.
- Aset tetap dalam ZIP; tidak diekstrak ke filesystem. Manifest mencatat member dan checksum. Retry memakai tujuan file dan block ID deterministik.

## Implementasi
- [Importer](<../../scripts/import_canonical.py>)
- [Unit test](<../../scripts/test_import_canonical.py>)

Jalankan dari root proyek:

```bash
python scripts/import_canonical.py
python -m unittest discover -s scripts -p test_import_canonical.py -v
```

## Validasi
Lima test lulus: path aman, archive traversal ditolak, HTML dibersihkan dan rowspan dipertahankan, tabel Markdown, serta determinisme/provenance pada sampel riil. Import seluruh korpus dijalankan dua kali dan jumlah tetap 330 sumber/36.126 blok.

## Keamanan
Batas 2.000 member, 250 MB uncompressed, rasio kompresi 200; tolak path traversal/absolute, symlink, enkripsi, ekstensi tidak diizinkan, nama duplikat dan CRC gagal. HTML viewer hanya boleh memakai sanitized_html, tidak raw_text. Sanitizer ini bukan renderer Markdown lengkap.

## Batasan
page_idx + 1 adalah posisi halaman hasil ekstraksi, belum verifikasi visual kesetaraan PDF asli. MD langsung tidak diberi halaman buatan. HTML tabel mempertahankan cell/span; belum melakukan ekspansi merged-cell menjadi grid penuh. Aset visual ditandai untuk review; tidak ada OCR ulang. Unit test belum mencakup setiap varian arsip berbahaya; review dan penguatan sebelum endpoint publik tetap diperlukan. Import belum terintegrasi database, API, antrean atau UI. Tidak ada indeks atau aturan yang diaktifkan.
