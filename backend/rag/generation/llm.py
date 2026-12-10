"""Chat LLM factory (docs/RAG_PIPELINE.md § 9).

`ChatOpenAI` with an OpenAI-compatible base URL: temperature 0, fixed seed, optional
streaming. The API key comes from `RAGConfig.llm_api_key` (`$LLM_API_KEY`); a missing key
raises `MissingLLMKeyError` instead of calling a provider with an empty bearer token.
"""

from typing import Any

from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from rag.config import RAGConfig


class MissingLLMKeyError(RuntimeError):
    """Raised when `LLM_API_KEY` is unset."""


def get_chat_model(config: RAGConfig | None = None, *, streaming: bool = False) -> ChatOpenAI:
    """Build the generation model from configuration.

    Args:
        config: Pipeline configuration (defaults to `RAGConfig()`).
        streaming: Enable token streaming (`ChatOpenAI.stream` / `astream`).

    Returns:
        Configured `ChatOpenAI`.

    Raises:
        MissingLLMKeyError: If no API key is configured.
    """
    cfg = config or RAGConfig()
    if not cfg.llm_api_key:
        raise MissingLLMKeyError(
            "LLM_API_KEY belum di-set — isi .env (LLM_BASE_URL, LLM_API_KEY, LLM_MODEL) dulu"
        )
    return ChatOpenAI(
        base_url=cfg.llm_base_url,
        api_key=SecretStr(cfg.llm_api_key),
        model=cfg.llm_model,
        temperature=cfg.llm_temperature,
        seed=cfg.llm_seed,
        streaming=streaming,
        timeout=cfg.llm_timeout,
        max_retries=cfg.llm_max_retries,
    )


def message_text(message: Any) -> str:
    """Text content of an LLM message (string or OpenAI content blocks)."""
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(block.get("text", ""))
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    return str(content)


def extract_usage(message: Any) -> dict[str, int]:
    """Prompt/completion token counts from a LangChain message (zeros when absent)."""
    usage = getattr(message, "usage_metadata", None) or {}
    if usage:
        return {
            "prompt_tokens": int(usage.get("input_tokens", 0)),
            "completion_tokens": int(usage.get("output_tokens", 0)),
        }
    metadata = getattr(message, "response_metadata", None) or {}
    token_usage = metadata.get("token_usage") or {}
    return {
        "prompt_tokens": int(token_usage.get("prompt_tokens", 0)),
        "completion_tokens": int(token_usage.get("completion_tokens", 0)),
    }
