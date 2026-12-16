# TASK-04 — Source Review

## Status
Dalam proses. Viewer offline dan pemeriksaan teknis seluruh korpus tersedia. Belum ada keputusan accepted/quarantined hasil review manusia untuk seluruh kandidat core; kriteria akhir TASK-04 belum terpenuhi.

## Output
- [Source viewer offline](<index.html>) — 330 halaman dokumen, navigasi per block ID, normalized/raw text, tabel, bbox dan referensi aset. Seluruh teks di-escape; tidak menjalankan HTML sumber.
- [Review queue](<review_queue.csv>) — hash sumber, waktu pemeriksaan teknis, finding counts, status review_required, kolom reviewer/decision kosong.
- [Summary](<summary.json>)
- [Generator viewer](<../../scripts/review_sources.py>)

## Temuan otomatis
- 330 dokumen ditahan untuk review, termasuk 22 kandidat core hasil heuristik TASK-02.
- 627 blok visual memerlukan pemeriksaan gambar/chart/equation.
- 138 blok teks kosong perlu diperiksa; belum dinyatakan error ekstraksi.
- 2 dokumen Markdown tanpa pemetaan halaman.
- 8 dokumen memiliki gap urutan page_idx pada blok: DOC-042, DOC-057, DOC-058, DOC-069, DOC-084, DOC-085, DOC-237, DOC-322. Ini bukan bukti halaman asli hilang: halaman bisa tidak memiliki blok.

## Review sampel berbasis teks
- [Aturan 2024, Pasal 37](<../corpus_audit/DOC-051.md#L795-L805>): ketentuan angkatan 2024 dan transisi tidak boleh dipisahkan dari syarat SKEM. Perlu validasi hasil chunking kelak.
- [Form cuti](<../corpus_audit/DOC-266.md>): tabel memiliki rowspan/colspan, kode FM.BAK 07 dan tanggal 01-10-2018. Mendukung prosedur, bukan dasar tunggal penentuan hak cuti.
- [Panduan FRS](<../corpus_audit/DOC-300.md#L1-L6>): terbatas tahun akademik 2022/2023, bukan panduan umum yang otomatis berlaku saat ini.

## Batasan dan langkah berikut
Viewer belum menampilkan gambar langsung dari ZIP dan belum merupakan integrasi admin UI. Tidak ada klaim inspeksi visual seluruh sumber atau kesetaraan dengan PDF asli. Buka viewer lokal lewat browser; tidak perlu server baru. Reviewer perlu memeriksa core, tabel, negasi, angka dan pasal, membandingkan aset asli, lalu mengisi identitas reviewer, waktu dan keputusan. Keberlakuan hukum tetap terpisah dari kualitas ekstraksi.
