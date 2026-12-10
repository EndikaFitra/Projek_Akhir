"""Tests for structlog configuration and request-scoped context."""

import json

import pytest
import structlog

from app.core.config import Settings
from app.core.logging import bind_request_id, clear_request_context, configure_logging
from app.core.middleware import incoming_request_id


def last_json_record(capsys: pytest.CaptureFixture[str]) -> dict[str, object]:
    """Parse the last JSON log line printed during the test."""
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    return json.loads(lines[-1])


def test_configure_logging_renders_json_and_merges_context() -> None:
    configure_logging()

    processors = structlog.get_config()["processors"]

    assert structlog.contextvars.merge_contextvars in processors
    assert any(isinstance(processor, structlog.processors.JSONRenderer) for processor in processors)


def test_request_id_is_merged_into_log_records(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging()
    bind_request_id("abc-123")
    try:
        structlog.get_logger("tests.logging").info("hello", foo=1)
    finally:
        clear_request_context()

    record = last_json_record(capsys)
    assert record["event"] == "hello"
    assert record["foo"] == 1
    assert record["request_id"] == "abc-123"
    assert record["level"] == "info"


def test_context_is_cleared_between_requests(
    capsys: pytest.CaptureFixture[str],
) -> None:
    bind_request_id("first")
    clear_request_context()
    structlog.get_logger("tests.logging").info("after")

    record = last_json_record(capsys)
    assert record["event"] == "after"
    assert "request_id" not in record


def test_incoming_request_id_accepts_only_safe_values() -> None:
    from starlette.requests import Request

    def make(value: str) -> Request:
        return Request(
            {
                "type": "http",
                "method": "GET",
                "path": "/",
                "headers": [(b"x-request-id", value.encode())],
            }
        )

    assert incoming_request_id(make("req-1.abc_2")) == "req-1.abc_2"
    assert incoming_request_id(make("bad value")) is None
    assert incoming_request_id(make("x" * 65)) is None
    assert incoming_request_id(make("\n")) is None


def test_default_settings_expose_llm_timeout_and_retries() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.LLM_TIMEOUT_SECONDS == 60.0
    assert settings.LLM_MAX_RETRIES == 2
