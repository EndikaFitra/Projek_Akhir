# Skema Basis Data

## 1. PostgreSQL (SQLAlchemy 2 + Alembic)

Konvensi: PK `UUID` (`uuid7` jika tersedia, else `uuid4`), `created_at`/`updated_at` `timestamptz` default `now()`, nama tabel jamak snake_case.

```mermaid
erDiagram
  users ||--o{ refresh_tokens : has
  users ||--o{ chat_sessions : owns
  chat_sessions ||--o{ messages : contains
  messages ||--o{ message_contexts : retrieved
  messages ||--o| feedback : rated
  users ||--o{ documents : uploaded_by
  documents ||--o{ ingestion_jobs : processed_by
  documents ||--o{ chunks : split_into
  evaluation_runs ||--o{ evaluation_results : has
```

### users
| Kolom | Tipe | Keterangan |
|---|---|---|
| id | uuid PK | |
| email | varchar(255) unique not null | lowercase |
| full_name | varchar(255) not null | |
| password_hash | varchar(255) not null | Argon2 |
| role | enum(`admin`,`user`) not null default `user` | |
| is_active | bool default true | |
| last_login_at | timestamptz null | |

### refresh_tokens
`id`, `user_id` FK→users (cascade), `token_hash` (sha256, unique), `expires_at`, `revoked_at` null.

### documents
| Kolom | Tipe | Keterangan |
|---|---|---|
| id | uuid PK | |
| doc_key | varchar unique | slug, mis. `peraturan-akademik-2024` |
| title | text | |
| category | varchar null | 16 kategori korpus |
| year | int null | |
| source_type | enum(`corpus_md`,`upload_pdf`,`upload_md`) | |
| file_path | text | lokasi file asli |
| source_url | text null | |
| sha256 | char(64) | deteksi duplikat |
| chunking_method | enum(`recursive`,`hierarchical`,`semantic`) | |
| status | enum(`uploaded`,`parsing`,`chunking`,`indexing`,`ready`,`failed`) | |
| error_message | text null | |
| is_active | bool default true | ikut retrieval? |
| chunk_count | int default 0 | |
| uploaded_by | uuid FK→users null | |

### ingestion_jobs
`id`, `document_id` FK (cascade), `status`, `stage`, `progress` (0–100), `started_at`, `finished_at`, `error_message`, `log` jsonb.

### chunks (mirror ringan untuk pratinjau & sitasi; vektor tetap di Chroma)
`id` (= chunk_id string PK), `document_id` FK (cascade), `method`, `index`, `text`, `n_tokens`, `heading_path` text, `bab`, `pasal`, `ayat`. Index: `(document_id, method, index)`.

### chat_sessions
`id`, `user_id` FK (cascade), `title` varchar(255), `created_at`, `updated_at`, `deleted_at` null (soft delete). Index `(user_id, updated_at desc)`.

### messages
| Kolom | Tipe |
|---|---|
| id | uuid PK |
| session_id | FK→chat_sessions (cascade) |
| role | enum(`user`,`assistant`) |
| content | text |
| rewritten_query | text null |
| citations | jsonb default `[]` |
| chunking_method | varchar null |
| model | varchar null |
| latency_ms | jsonb null |
| usage | jsonb null |
| status | enum(`complete`,`error`,`streaming`) |

### message_contexts (log retrieval — untuk evaluasi)
`id`, `message_id` FK (cascade), `chunk_id`, `rank`, `dense_rank` null, `bm25_rank` null, `rrf_score` float, `text_snapshot` text.

### feedback
`id`, `message_id` FK unique, `user_id` FK, `rating` smallint (`1` / `-1`), `comment` text null.

### evaluation_runs
`id`, `run_type` enum(`offline`,`online`), `run_key` (folder `artifacts/experiments/{run_id}`), `methods` text[], `config` jsonb, `summary` jsonb (`{method: {metric: mean}}`), `status`, `started_at`, `finished_at`.

### evaluation_results
`id`, `run_id` FK (cascade), `method`, `question_id` null, `message_id` null, `metrics` jsonb.

## 2. ChromaDB

| Koleksi | Isi |
|---|---|
| `chunks_recursive` | Indeks eksperimen recursive |
| `chunks_hierarchical` | Indeks eksperimen hierarchical |
| `chunks_semantic` | Indeks eksperimen semantic |

Produk membaca koleksi `chunks_{ACTIVE_CHUNKING_METHOD}`; unggahan baru diindeks ke koleksi sesuai metode yang dipilih admin.

Metadata per vektor: `doc_id`, `document_uuid`, `title`, `category`, `year`, `heading_path`, `bab`, `pasal`, `ayat`, `index`, `n_tokens`, `is_active`.

## 3. BM25
`artifacts/bm25/{method}.pkl` — dibangun ulang dari tabel `chunks` (filter `is_active` diterapkan saat query dengan memfilter `chunk_ids` dokumen aktif).
