# TASK-07 — Implementasi Tiga Metode Chunking

## Status
Selesai: tiga chunker dibangun dari canonical input identik, dengan manifest beku dan 8 unit test (total suite 27 test lulus).

## Build
- Build ID: build-fb1b64540262f7c7
- Corpus digest: fb1b64540262f7c70fae7827440bd3d6d1cf9002721ec1e56c51070a5d3f849f
- Corpus: seluruh 330 dokumen, tanpa filter review_status atau corpus_role (didokumentasikan agar tidak tampak seperti seleksi kurasi)

| Strategi | Dokumen | Chunk | Rata-rata token | Median | p95 | Maks | Provider hilang |
|---|---:|---:|---:|---:|---:|---:|---:|
| Recursive | 330 | 2.485 | 336,8 | 383 | 400 | 400 | 0 |
| Hierarchical | 330 | 17.142 | 48,8 | 20 | 179 | 900 | 0 |
| Semantic | 330 | 18.062 | 46,3 | 13 | 222 | 600 | 0 |

Recursive dan Semantic memuat total 836.997 token; Hierarchical juga 836.997. Angka ini mengecualikan header, footer dan page_number, serta blok image/chart tanpa teks.

## Definisi implementasi
- Recursive: paket paragraf, lalu kalimat, lalu potongan keras per batas kata bila satu unit melebihi batas; target 400 token.
- Hierarchical: mengikuti heading_path PASAL; heading digabung sebagai pembuka Pasal, Pasal besar dipotong dengan provenance tetap.
- Semantic: baseline TF-IDF kosinus leksikal antar-blok berurutan (threshold 0,18, window 3). BUKAN model embedding; pada TASK-08 perlu diganti atau dibandingkan dengan embedding sungguhan.
- Token dihitung dengan regex kata/tanda baca; perkiraan, bukan tokenizer model tertentu.

## Berkas
- [Strategi](<../../chunking/strategies.py>), [util](<../../chunking/common.py>), [builder](<../../scripts/build_chunks.py>), [test](<../../scripts/test_chunking.py>)
- Data: build-fb1b64540262f7c7/recursive.jsonl, hierarchical.jsonl, semantic.jsonl, manifest.json

## Batasan
Ukuran chunk tidak dinormalisasi ke tokenizer model; Hierarchical dan Semantic menghasilkan chunk sangat kecil (median 20 dan 13 token) karena dokumen non-pasal, formulir dan tabel — ini adalah karakteristik nyata yang akan diukur, bukan kesalahan. Belum ada evaluasi retrieval. Parameter belum di-tuning pada dev set; tuning berada pada TASK-11 dengan budget setara. Semantic baseline tanpa embedding harus diganti sebelum klaim ilmiah final.
