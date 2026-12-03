"""Domain errors and their uniform JSON representation (`{error: {code, message, details}}`)."""

from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse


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


async def rate_limit_handler(_: Request, exc: Exception) -> JSONResponse:
    """Render slowapi's `RateLimitExceeded` in the same error shape."""
    detail = getattr(exc, "detail", None)
    return JSONResponse(
        status_code=429,
        content=error_body(
            "RATE_LIMITED", "Terlalu banyak percobaan. Silakan coba lagi nanti.", detail
        ),
    )
