"""Bounded retry for transient failures of the OpenAI-compatible router.

The evaluation router intermittently answers ``503 ... temporarily overloaded
upstream`` (a capacity spike, not a quota error) or drops a request with a
timeout. `instructor`'s own retry only covers validation errors, so a single
spike used to discard a whole generation or judge call. Retrying here keeps the
controlled variables unchanged: same model, prompt, temperature and seed.

Only errors that look transient are retried; anything else propagates
immediately so real bugs are not hidden.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

# Substrings seen in transient router failures (HTTP 5xx/429 and timeouts).
_TRANSIENT_HINTS: tuple[str, ...] = (
    "temporarily overloaded",
    "503",
    "502",
    "504",
    "429",
    "rate limit",
    "timed out",
    "timeout",
    "connection",
    "try again",
)

DEFAULT_ATTEMPTS = 4
DEFAULT_BASE_DELAY = 15.0
DEFAULT_MAX_DELAY = 120.0


def is_transient(exc: BaseException) -> bool:
    """Whether ``exc`` looks like a temporary router/network failure."""
    text = f"{type(exc).__name__}: {exc}".lower()
    return any(hint in text for hint in _TRANSIENT_HINTS)


async def retry_transient[T](
    operation: Callable[[], Awaitable[T]],
    *,
    attempts: int = DEFAULT_ATTEMPTS,
    base_delay: float = DEFAULT_BASE_DELAY,
    max_delay: float = DEFAULT_MAX_DELAY,
) -> T:
    """Await ``operation()``, retrying transient failures with exponential backoff.

    Args:
        operation: Zero-argument coroutine factory to (re)invoke.
        attempts: Total attempts, including the first.
        base_delay: Delay before the second attempt, doubled per retry.
        max_delay: Upper bound for a single delay.

    Returns:
        The value returned by a successful attempt.

    Raises:
        BaseException: The last error, when it is not transient or attempts run out.
    """
    delay = base_delay
    last: BaseException | None = None
    for attempt in range(1, max(1, attempts) + 1):
        try:
            return await operation()
        except Exception as exc:
            last = exc
            if attempt >= attempts or not is_transient(exc):
                raise
            await asyncio.sleep(delay)
            delay = min(delay * 2, max_delay)
    assert last is not None  # pragma: no cover - loop always returns or raises
    raise last
