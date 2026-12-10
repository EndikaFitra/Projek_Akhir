"""Bounded retry for transient router failures (`eval/retry.py`)."""

from __future__ import annotations

import pytest

from eval.retry import is_transient, retry_transient


class TransientError(RuntimeError):
    """Stand-in for the router's 503 capacity spikes."""


class PermanentError(RuntimeError):
    """A real bug that must not be retried."""


def test_is_transient_matches_router_capacity_spikes() -> None:
    assert is_transient(TransientError("Error code: 503 - temporarily overloaded upstream"))
    assert is_transient(TimeoutError("Request timed out."))
    assert not is_transient(PermanentError("'NoneType' object is not subscriptable"))


async def test_retry_transient_returns_first_success() -> None:
    calls = 0

    async def operation() -> int:
        nonlocal calls
        calls += 1
        return 7

    assert await retry_transient(operation, base_delay=0) == 7
    assert calls == 1


async def test_retry_transient_recovers_after_transient_failures() -> None:
    calls = 0

    async def operation() -> str:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise TransientError("Error code: 503 - temporarily overloaded upstream")
        return "ok"

    assert await retry_transient(operation, attempts=4, base_delay=0) == "ok"
    assert calls == 3


async def test_retry_transient_reraises_permanent_error_immediately() -> None:
    calls = 0

    async def operation() -> str:
        nonlocal calls
        calls += 1
        raise PermanentError("bad reference")

    with pytest.raises(PermanentError):
        await retry_transient(operation, attempts=4, base_delay=0)
    assert calls == 1


async def test_retry_transient_gives_up_after_attempts() -> None:
    calls = 0

    async def operation() -> str:
        nonlocal calls
        calls += 1
        raise TransientError("Error code: 503 - temporarily overloaded upstream")

    with pytest.raises(TransientError):
        await retry_transient(operation, attempts=3, base_delay=0)
    assert calls == 3
