"""Domain errors and their uniform JSON representation (`{error: {code, message, details}}`)."""

from typing import Any

import structlog
from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = structlog.get_logger(__name__)

_STATUS_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    422: "UNPROCESSABLE_ENTITY",
    429: "RATE_LIMITED",
    500: "INTERNAL_ERROR",
}
_DEFAULT_MESSAGES = {
    400: "Permintaan tidak valid",
    401: "Autentikasi diperlukan",
    403: "Anda tidak memiliki akses ke resource ini",
    404: "Resource tidak ditemukan",
    405: "Metode HTTP tidak didukung",
    409: "Terjadi konflik data",
    422: "Data permintaan tidak valid",
    429: "Terlalu banyak permintaan",
    500: "Terjadi kesalahan pada server",
}


class ApiError(Exception):
    """An error that maps directly to an HTTP response.

    Args:
        status_code: HTTP status.
        code: Stable machine-readable code (e.g. ``INVALID_CREDENTIALS``).
        message: Human-readable Indonesian message.
        details: Optional structured details (never secrets).
    """

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


class UnauthorizedError(ApiError):
    """Missing, malformed, expired or revoked access token."""

    def __init__(self, message: str = "Token akses tidak valid atau sudah kedaluwarsa") -> None:
        super().__init__(401, "UNAUTHORIZED", message)


class InvalidCredentialsError(ApiError):
    """Wrong email/password or inactive account."""

    def __init__(self, message: str = "Email atau password salah") -> None:
        super().__init__(401, "INVALID_CREDENTIALS", message)


class InvalidRefreshTokenError(ApiError):
    """Unknown, revoked or expired refresh token."""

    def __init__(self) -> None:
        super().__init__(401, "INVALID_REFRESH_TOKEN", "Refresh token tidak valid")


class ForbiddenError(ApiError):
    """Authenticated user lacks the required role."""

    def __init__(self, message: str = "Anda tidak memiliki akses ke resource ini") -> None:
        super().__init__(403, "FORBIDDEN", message)


class NotFoundError(ApiError):
    """Resource does not exist (or is not visible to the caller)."""

    def __init__(self, message: str = "Resource tidak ditemukan") -> None:
        super().__init__(404, "NOT_FOUND", message)


class ConflictError(ApiError):
    """Business uniqueness conflict (duplicate email, sha256, ...)."""

    def __init__(self, code: str, message: str, details: Any | None = None) -> None:
        super().__init__(409, code, message, details)


class InvalidPasswordError(ApiError):
    """Old password mismatch or a too-weak new password."""

    def __init__(self, message: str = "Password lama salah") -> None:
        super().__init__(400, "INVALID_PASSWORD", message)


def error_body(code: str, message: str, details: Any | None = None) -> dict[str, Any]:
    """Uniform error payload."""
    return {"error": {"code": code, "message": message, "details": details}}


async def api_error_handler(_: Request, exc: Exception) -> JSONResponse:
    """Render `ApiError` as the documented error body."""
    assert isinstance(exc, ApiError)
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(exc.code, exc.message, exc.details),
    )


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


async def validation_error_handler(_: Request, exc: Exception) -> JSONResponse:
    """Render FastAPI request validation errors in the uniform error shape."""
    assert isinstance(exc, RequestValidationError)
    return JSONResponse(
        status_code=422,
        content=error_body(
            "VALIDATION_ERROR",
            _DEFAULT_MESSAGES[422],
            jsonable_encoder(exc.errors()),
        ),
    )


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Render Starlette/FastAPI `HTTPException` in the uniform error shape.

    Keeps response headers such as ``WWW-Authenticate`` and ``Allow``.
    """
    assert isinstance(exc, StarletteHTTPException)
    default = _DEFAULT_MESSAGES.get(exc.status_code, "Permintaan gagal")
    detail = exc.detail
    message = detail if isinstance(detail, str) and detail else default
    if isinstance(detail, str) and detail in {"Not Found", "Method Not Allowed"}:
        message = default
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(
            _STATUS_CODES.get(exc.status_code, "HTTP_ERROR"),
            message,
            None if message == detail else detail,
        ),
        headers=getattr(exc, "headers", None),
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Log and render an unexpected exception as a 500 with the request id."""
    request_id = _request_id(request)
    logger.exception(
        "unhandled_error", request_id=request_id, path=request.url.path, error=repr(exc)
    )
    return JSONResponse(
        status_code=500,
        content=error_body(
            "INTERNAL_ERROR",
            _DEFAULT_MESSAGES[500],
            {"request_id": request_id} if request_id else None,
        ),
    )


async def rate_limit_handler(_: Request, exc: Exception) -> JSONResponse:
    """Render slowapi's `RateLimitExceeded` in the same error shape."""
    detail = getattr(exc, "detail", None)
    return JSONResponse(
        status_code=429,
        content=error_body(
            "RATE_LIMITED", "Terlalu banyak percobaan. Silakan coba lagi nanti.", detail
        ),
    )
