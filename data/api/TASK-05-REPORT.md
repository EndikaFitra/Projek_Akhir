# TASK-05 — Database dan API Fondasi

## Status
Selesai untuk fondasi lokal read-only: migration reprodusibel, seed tervalidasi, dan API provenance dengan 8 test lulus.

## Hasil
- 1 migration (initial_corpus_schema), dijalankan idempoten; reseed kedua tidak menggandakan baris.
- Seed: 330 source_artifacts, 330 document_metadata, 36.126 canonical_blocks, 1.712 source_assets.
- API read-only stdlib (Python 3.14); tanpa penambahan dependency.
- Seeder menolak dokumen jika hash canonical tidak sama dengan hash sumber.

## Endpoint
GET /api/v1/health, /documents, /documents/{id}, /documents/{id}/blocks, /documents/{id}/assets, /documents/{id}/relations, /blocks, /duplicates.

## Validasi
Test mencakup limit tidak valid, method selain GET, dokumen tidak ditemukan, route traversal, metadata DOC-051 tetap pending_review/unknown dengan verified_title null, dan 32 kelompok duplikat.

## Cara menjalankan
```bash
python db/migrate.py
python api/server.py
python -m unittest discover -s scripts -p test_api.py -v
```

## Perubahan dari blueprint
Blueprint menargetkan FastAPI/PostgreSQL. Lingkungan saat ini tidak memiliki fastapi/pip, sehingga fondasi memakai SQLite + stdlib. Ini sengaja read-only, bukan pengganti target produksi. Migration perlu diporting atau diganti dengan Alembic/PostgreSQL sebelum deployment.

## Batasan
Belum ada endpoint tulis, autentikasi/RBAC, antrean impor, atau penyajian aset dari ZIP (TASK-06). Tidak ada klaim batch import DB atau aktivasi dokumen. Persetujuan TASK-04 masih ditunda; seluruh dokumen tetap review_required dan applicability unknown.
