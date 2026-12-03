"""Prompt templates (docs/RAG_PIPELINE.md § 8), version `v1`.

The system prompt is verbatim from the specification (Bahasa Indonesia). The user prompt
numbers each context so the model can cite ``[n]``; `parse_citations` maps those numbers
back to chunks.
"""

from collections.abc import Sequence
from typing import Any

from rag.retrieval.hybrid import RetrievedChunk

PROMPT_VERSION = "v1"

REFUSAL_ANSWER = (
    "Maaf, informasi tersebut tidak ditemukan dalam dokumen peraturan yang tersedia. "
    "Silakan menghubungi bagian akademik untuk informasi lebih lanjut."
)

SYSTEM_PROMPT = "\n".join(
    [
        "Anda adalah asisten layanan informasi peraturan akademik Politeknik Elektronika "
        "Negeri Surabaya (PENS).",
        "Aturan:",
        "1. Jawab HANYA berdasarkan KONTEKS di bawah. Jangan gunakan pengetahuan di luar konteks.",
        '2. Jika konteks tidak memuat jawabannya, katakan: "Maaf, informasi tersebut tidak '
        'ditemukan dalam dokumen peraturan yang tersedia." lalu sarankan menghubungi '
        "bagian akademik.",
        "3. Sertakan rujukan sumber dalam format [n] sesuai nomor konteks, dan sebut nama "
        "dokumen serta Pasal/Ayat bila tersedia.",
        "4. Jika terdapat beberapa versi peraturan, utamakan versi terbaru dan sebutkan tahunnya.",
        "5. Jawab ringkas, jelas, dalam Bahasa Indonesia baku. Gunakan daftar bernomor "
        "untuk prosedur.",
    ]
)

USER_TEMPLATE = """KONTEKS:
{contexts}

PERTANYAAN: {question}
JAWABAN:"""


def context_heading(chunk: RetrievedChunk) -> str:
    """``"{title} — {heading_path}"`` from chunk metadata (empty parts skipped)."""
    metadata: dict[str, Any] = chunk.metadata
    title = str(metadata.get("title") or "").strip()
    path = metadata.get("heading_path") or []
    heading = " > ".join(str(part) for part in path) if isinstance(path, list) else str(path)
    parts = [part for part in (title, heading) if part]
    return " — ".join(parts)


def format_contexts(contexts: Sequence[RetrievedChunk]) -> str:
    """Numbered context block (``[1]``, ``[2]``, ...) in retrieval order."""
    blocks = [
        f"[{n}] ({context_heading(chunk)})\n{chunk.text.strip()}"
        for n, chunk in enumerate(contexts, start=1)
    ]
    return "\n\n".join(blocks)


def build_user_prompt(contexts: Sequence[RetrievedChunk], question: str) -> str:
    """Render the user prompt for ``question`` with numbered contexts."""
    return USER_TEMPLATE.format(contexts=format_contexts(contexts), question=question.strip())
