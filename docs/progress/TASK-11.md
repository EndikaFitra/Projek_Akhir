# TASK-11 · Tuning (opsional) pada dev set

**Status:** **dilewati secara sadar** · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-06

## Keputusan

TASK-11 bersifat opsional di [TASKS.md](../TASKS.md). Tuning tidak dijalankan dan parameter
default dibekukan untuk seluruh eksperimen.

## Alasan

1. **Keadilan perbandingan.** Tujuan eksperimen adalah membandingkan *metode chunking* pada
   pipeline yang identik. Tuning per metode mengubah `chunk_size`/`overlap`/`percentile`
   secara berbeda antar-metode, sehingga selisih skor tidak lagi dapat diatribusikan pada
   strategi chunking. Ini bertentangan dengan aturan variabel terkontrol di
   [AGENTS.md](../../AGENTS.md) § 3.5 dan [EVALUATION.md](../EVALUATION.md) § 5.
2. **Anggaran.** Satu titik grid butuh chunk + embed + index ulang (semantic: ± 11 menit di
   GPU untuk 303 dokumen) ditambah judging ulang 6 metrik × 18 item dev. Anggaran tersebut
   lebih bernilai dialokasikan ke run test set 3 metode (75 item) yang menjadi luaran utama.
3. **Tidak ada sinyal underfitting.** Dev run dengan parameter default menghasilkan skor yang
   wajar pada semua metode; tidak ada indikasi chunk terlalu kecil/besar yang menuntut
   penyetelan ulang sebelum run final.

## Konfigurasi yang dibekukan

| Metode | Parameter |
|---|---|
| `recursive` | `chunk_size=512`, `chunk_overlap=64`, tokenizer `cl100k_base` |
| `hierarchical` | `chunk_size=512`, `chunk_overlap=64`, `min_chunk_tokens=32`, metadata induk diwariskan |
| `semantic` | `breakpoint_threshold_type=percentile`, `breakpoint_threshold_amount=95`, `buffer_size=1` |

Sumber: [RAG_PIPELINE.md](../RAG_PIPELINE.md) § 3 dan `artifacts/chunks/manifest.json`
(`chunk_size=512`, `chunk_overlap=64`, `min_chunk_tokens=32`).

## Pencatatan

- [EVALUATION.md](../EVALUATION.md) § 8 Changelog: baris 2026-12-06 mencatat TASK-11 dilewati
  beserta alasannya dan daftar parameter yang dibekukan.
- [TASKS.md](../TASKS.md) TASK-11 ditandai selesai dengan catatan "dilewati secara sadar".
- `run_manifest.json` setiap run menyimpan parameter chunking aktual lewat
  `config.json` → `chunking.{method}.params`, sehingga pembaca laporan dapat memverifikasi
  bahwa ketiga metode memakai konfigurasi yang tercatat di atas.

## Keterbatasan

- Tidak ada tabel tuning, sehingga klaim "parameter default sudah optimal" **tidak** dapat
  dibuat. Laporan hanya boleh menyatakan bahwa perbandingan dilakukan pada konfigurasi
  default yang identik dan dibekukan.
- Bila penguji meminta bukti sensitivitas hyperparameter, grid tuning harus dijalankan
  sebagai pekerjaan tambahan dan dicatat sebagai baris baru di Changelog § 8.
