# Spesifikasi Pipeline RAG

Semua parameter berada di `backend/rag/config.py` (`RAGConfig`, pydantic) dan dapat di-override env. Nilai di bawah = default.

## 1. Kontrak Data

```python
from dataclasses import dataclass, field

@dataclass(frozen=True)
class Chunk:
    chunk_id: str            # sha1(doc_id|method|index|text)[:16]
    doc_id: str
    method: str              # "recursive" | "hierarchical" | "semantic"
    index: int               # urutan dalam dokumen
    text: str                # teks yang di-embed & di-index BM25
    metadata: dict = field(default_factory=dict)
    # metadata wajib: title, category, year, source_url,
    #   heading_path (list[str]), bab, pasal, ayat (str|None), n_tokens
```

Antarmuka chunker:

```python
class Chunker(Protocol):
    name: str
    def split(self, doc: NormalizedDocument) -> list[Chunk]: ...
```

Registrasi via `rag/chunking/registry.py` → `get_chunker(name, config)`.

## 2. Metode Chunking (variabel bebas eksperimen)

### 2.1 Recursive — `RecursiveCharacterTextSplitter`
- `from_tiktoken_encoder(encoding_name="cl100k_base", chunk_size=512, chunk_overlap=64)`.
- Separator: `["\n\n", "\n", ". ", " ", ""]`.
- Input: markdown ternormalisasi **tanpa** memanfaatkan heading sebagai batas.
- Metadata hierarki (`bab/pasal`) diisi **pasca-hoc** dari posisi offset karakter chunk terhadap peta heading dokumen (untuk sitasi saja; tidak memengaruhi pemotongan).

### 2.2 Hierarchical — MinerU + Header-based Splitting
- `headers_to_split_on=[("#","bab"),("##","bagian"),("###","paragraf"),("####","pasal")]`, `strip_headers=False`.
- Korpus awal sudah markdown (hasil ekstraksi MinerU) → lewati parsing; PDF unggahan baru → MinerU Cloud API v4 (`model_version="vlm"`, `language="auto"`, output ZIP → Markdown) → normalisasi yang sama.
- Segmen > 512 token dipecah lagi dengan Recursive splitter (chunk_size 512, overlap 64) dengan **metadata induk diwariskan**; segmen < 32 token digabung ke segmen berikutnya dalam induk yang sama.
- **Contextual header**: teks yang di-embed diawali `"{title} > {bab} > {pasal}\n"` agar setiap chunk membawa konteks induk.
- Ayat diambil dari baris `(n)` pertama di chunk untuk metadata `ayat`.

### 2.3 Semantic — `SemanticChunker` (langchain-experimental)
- Embedding = **model yang sama** dengan retrieval (`bge-m3`).
- `breakpoint_threshold_type="percentile"`, `breakpoint_threshold_amount=95`, `buffer_size=1`.
- Pemisahan kalimat: regex yang tidak memotong singkatan Indonesia umum (`dst.`, `dll.`, `No.`, `Pasal 1 ayat (2)`), serta memperlakukan baris ayat/huruf sebagai kalimat.
- Post-processing: chunk > 512 token dipecah recursive; < 32 token digabung.
- **Harus memakai embedding sungguhan** (bukan TF-IDF seperti percobaan lama).

### 2.4 Keadilan perbandingan
- Batas maksimum 512 token & minimum 32 token sama untuk ketiganya.
- Laporkan statistik per metode (jumlah chunk, mean/median/p95 token) di `artifacts/chunks/manifest.json`.
- Tuning parameter (opsional) hanya pada **dev set**, dengan anggaran percobaan yang sama per metode.

## 3. Embedding

- Model: `BAAI/bge-m3` (dense, 1024 dim), `normalize_embeddings=True`, batch 32.
- Perangkat: `EMBEDDING_DEVICE` (`cuda`/`cpu`); default di kode = `cuda` bila tersedia. Batch diurutkan menurut panjang teks lalu dikembalikan ke urutan input, karena encoder mem-pad setiap batch ke teks terpanjang — pengurutan panjang memangkas waktu ±30% tanpa mengubah vektor.
- Singleton per proses; cache model di volume `hf_cache`.
- Teks dokumen & kueri tidak memakai prefix (bge-m3 tidak memerlukannya). Jika model diganti ke keluarga E5, tambahkan prefix `query: ` / `passage: `.

## 4. Vector Store — ChromaDB
- Koleksi: `chunks_{method}`, `metadata={"hnsw:space": "cosine"}`.
- `upsert(ids, embeddings, documents, metadatas)`; metadata hanya tipe primitif (list → string `" > "`-joined).
- Filter `where={"is_active": True}` saat query (dokumen nonaktif tidak di-retrieve).

## 5. Sparse Index — BM25
- `rank_bm25.BM25Okapi(k1=1.5, b=0.75)`.
- Tokenizer: lowercase → hapus tanda baca **kecuali** pola angka romawi/angka (agar `pasal 12`, `bab iv` tetap token) → split whitespace → buang stopword Bahasa Indonesia (daftar statis di `rag/retrieval/stopwords_id.txt`). Tanpa stemming (opsional Sastrawi jika terbukti membantu di dev set — catat di TECH_STACK).
- Persistensi: `artifacts/bm25/{method}.pkl` berisi `{chunk_ids, tokenized_corpus, bm25}`; rebuild penuh bila ada perubahan dokumen; reload dengan lock.

## 6. Hybrid Retrieval + RRF

```python
def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Gabungkan beberapa daftar peringkat chunk_id. Skor = Σ 1/(k + rank), rank mulai 1."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
```

- Dense top-20 dan BM25 top-20 dijalankan **paralel** (`asyncio.gather` + `run_in_executor`).
- Ambil `final_k=5` setelah RRF.
- Komponen ini **konstan** untuk ketiga metode chunking.
- Opsional ablation (bukan inti): dense-only & BM25-only, untuk analisis tambahan.

## 7. Query Rewriting (multi-turn, produk saja)
- Jika sesi memiliki riwayat, LLM menulis ulang pertanyaan terakhir menjadi pertanyaan mandiri (maks 3 pasang pesan terakhir).
- **Dimatikan saat eksperimen** (dataset uji single-turn).

## 8. Prompt (Bahasa Indonesia)

System prompt (`rag/generation/prompts.py`, versi dicatat `PROMPT_VERSION = "v1"`):

```text
Anda adalah asisten layanan informasi peraturan akademik Politeknik Elektronika Negeri Surabaya (PENS).
Aturan:
1. Jawab HANYA berdasarkan KONTEKS di bawah. Jangan gunakan pengetahuan di luar konteks.
2. Jika konteks tidak memuat jawabannya, katakan: "Maaf, informasi tersebut tidak ditemukan dalam dokumen peraturan yang tersedia." lalu sarankan menghubungi bagian akademik.
3. Sertakan rujukan sumber dalam format [n] sesuai nomor konteks, dan sebut nama dokumen serta Pasal/Ayat bila tersedia.
4. Jika terdapat beberapa versi peraturan, utamakan versi terbaru dan sebutkan tahunnya.
5. Jawab ringkas, jelas, dalam Bahasa Indonesia baku. Gunakan daftar bernomor untuk prosedur.
```

User prompt:

```text
KONTEKS:
[1] ({title} — {heading_path})
{text}
...
PERTANYAAN: {question}
JAWABAN:
```

## 9. Generasi & Sitasi
- LLM via `langchain-openai` `ChatOpenAI(base_url, model, temperature=0, seed=42, streaming=True)`.
- Parser sitasi: ekstrak `[n]` dari jawaban → map ke chunk ke-n → kembalikan `citations=[{n, chunk_id, doc_id, title, bab, pasal, ayat, snippet}]`. Chunk yang tidak dikutip tetap disimpan di log retrieval.
- Respons pipeline:

```python
@dataclass
class RAGResult:
    answer: str
    citations: list[Citation]
    contexts: list[RetrievedChunk]   # chunk_id, text, dense_rank, bm25_rank, rrf_score
    rewritten_query: str | None
    latency_ms: dict[str, int]       # retrieval, generation, total
    usage: dict[str, int]            # prompt_tokens, completion_tokens
```

## 10. CLI (`python -m rag.cli`)

| Perintah | Fungsi |
|---|---|
| `normalize --source ../data/documents` | Buat `artifacts/corpus/documents.jsonl` + report |
| `chunk --method {recursive,hierarchical,semantic,all}` | Tulis `artifacts/chunks/{method}.jsonl` + statistik |
| `index --method …` | Embedding → Chroma, BM25 → pkl, statistik → `artifacts/index/manifest.json` |
| `query --method hierarchical "Bagaimana prosedur cuti akademik?"` | Uji cepat end-to-end |
