# TASK-02 — Kurasi Metadata: Hasil Tahap Awal

## Status
Ekstraksi kandidat selesai untuk 330 artefak. **TASK-02 belum selesai sepenuhnya:** verifikasi identitas seluruh dokumen, pemilihan korpus dan resolusi relasi versi masih memerlukan review isi. Tidak ada dokumen diaktifkan.

## Hasil
- 330 record kandidat metadata dengan path dan hash sumber.
- 89 artefak berada dalam 32 kelompok teks identik; tidak dilakukan merge legal otomatis.
- 1 kandidat title mismatch (DOC-003).
- 60 nomor, 68 tahun dan 70 penerbit belum berhasil diekstrak.
- 326 kutipan kandidat relasi/referensi; target dan jenis relasi belum diverifikasi. Pencocokan kata bisa false positive, bukan bukti pencabutan.
- Kandidat scope: 22 core, 51 service_support, 235 institutional_reference, 22 excluded. Semua merupakan heuristik yang perlu ditinjau; core dapat terdeteksi hanya karena penyebutan aturan lain.

## Output
- [Metadata kandidat JSON](<metadata_candidates.json>)
- [Lembar review CSV](<metadata_review.csv>)
- [Antrean issue](<review_queue.csv>)
- [Kutipan kandidat relasi](<relation_candidates.json>)
- [Ringkasan](<summary.json>)
- [Skrip reproduksi](<../../scripts/curate_metadata.py>)

## Kebijakan keselamatan
verified_title tetap null; applicability_status unknown; approved_by/at null. Judul/nomor/tahun/jenis adalah kandidat dari teks pembuka dan dapat berasal dari rujukan yang dikutip. Tanggal berlaku, angkatan dan scope program belum diisi apabila belum terverifikasi. Nilai tidak ditebak dari filename.

## Validasi
Skrip berhasil berjalan dengan exit code 0; mengecek jumlah dan keunikan ID serta keberadaan path bukti. Pemeriksaan ini memvalidasi struktur keluaran, bukan akurasi metadata.

## Pekerjaan berikutnya
Review kandidat berdasarkan bukti per dokumen; lengkapi identitas; tentukan jenis hukum dari judul utama, bukan kutipan Mengingat; petakan relasi revises/amends/supersedes ke ID tujuan dengan evidence; tetapkan historis/aktif dan korpus final hanya setelah konfirmasi pengelola akademik.
