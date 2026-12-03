"""ASGI middleware that assigns a request id and logs one line per request."""

import re
import time
import uuid

import structlog
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging import bind_request_id, clear_request_context

logger = structlog.get_logger(__name__)

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def incoming_request_id(request: Request) -> str | None:
    """Return the caller's `X-Request-ID` when it is safe to echo, else ``None``."""
    value = request.headers.get("X-Request-ID", "").strip()
    return value if _REQUEST_ID_RE.fullmatch(value) else None


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Bind a request id for logs and return it in the `X-Request-ID` header."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = incoming_request_id(request) or uuid.uuid4().hex
        request.state.request_id = request_id
        clear_request_context()
        bind_request_id(request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception(
                "request.failed",
                method=request.method,
                path=request.url.path,
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
            )
            clear_request_context()
            raise
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request.completed",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
        )
        clear_request_context()
        return response
