"""Query rewriting for multi-turn chats (docs/RAG_PIPELINE.md § 7).

Only the product uses this; the experiment runs single-turn questions and keeps
``rewrite=False`` so every method sees the same query.
"""

from collections.abc import Sequence
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from rag.generation.llm import message_text

MAX_HISTORY_PAIRS = 3

REWRITE_SYSTEM_PROMPT = (
    "Anda menulis ulang pertanyaan pengguna menjadi satu pertanyaan mandiri dalam Bahasa "
    "Indonesia, dengan memakai riwayat percakapan untuk mengganti kata ganti atau rujukan "
    "implisit. Jangan menjawab pertanyaannya. Balas HANYA dengan pertanyaan yang ditulis "
    "ulang, tanpa penjelasan."
)


def _history_block(history: Sequence[tuple[str, str]]) -> str:
    pairs = list(history)[-MAX_HISTORY_PAIRS * 2 :]
    lines = [f"{role}: {text}" for role, text in pairs]
    return "\n".join(lines)


def build_rewrite_messages(question: str, history: Sequence[tuple[str, str]]) -> list[Any]:
    """System + human messages for the rewriting call (history capped at 3 pairs)."""
    human = f"RIWAYAT:\n{_history_block(history)}\n\nPERTANYAAN TERAKHIR: {question}"
    return [SystemMessage(content=REWRITE_SYSTEM_PROMPT), HumanMessage(content=human)]


def rewrite_query(question: str, history: Sequence[tuple[str, str]], llm: Any) -> str:
    """Rewrite ``question`` with ``history`` (sync); falls back to ``question`` if empty."""
    if not history:
        return question
    response = llm.invoke(build_rewrite_messages(question, history))
    rewritten = message_text(response).strip()
    return rewritten or question


async def arewrite_query(question: str, history: Sequence[tuple[str, str]], llm: Any) -> str:
    """Async `rewrite_query`."""
    if not history:
        return question
    response = await llm.ainvoke(build_rewrite_messages(question, history))
    rewritten = message_text(response).strip()
    return rewritten or question
