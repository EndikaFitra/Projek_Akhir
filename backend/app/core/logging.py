"""structlog configuration and request-scoped logging context.

Logs are emitted as one JSON object per line when ``json_logs`` is enabled, and the
current ``request_id`` is merged into every record through structlog's contextvars.
"""

import logging

import structlog
from structlog.contextvars import bind_contextvars, clear_contextvars

_configured = False


def configure_logging(*, json_logs: bool = True, level: int = logging.INFO) -> None:
    """Configure structlog (idempotent) for JSON or console output.

    Args:
        json_logs: Render one JSON object per line (production) instead of coloured text.
        level: Minimum level for the structlog logger wrapper.
    """
    global _configured
    renderer: structlog.types.Processor = (
        structlog.processors.JSONRenderer() if json_logs else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
    if not _configured:
        logging.basicConfig(format="%(message)s", level=level)
        _configured = True


def bind_request_id(request_id: str) -> None:
    """Attach ``request_id`` to every log record emitted in the current context."""
    bind_contextvars(request_id=request_id)


def clear_request_context() -> None:
    """Drop all context variables (called at the end of a request)."""
    clear_contextvars()
