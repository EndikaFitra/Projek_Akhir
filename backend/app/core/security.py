"""Password hashing (Argon2) and JWT helpers."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import Settings

ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE = "access"
REFRESH_TOKEN_BYTES = 48

_password_hash = PasswordHash.recommended()


class InvalidTokenError(Exception):
    """Access token could not be decoded or is not an access token."""


def hash_password(password: str) -> str:
    """Argon2 hash of ``password`` (CPU-bound; call from a worker thread)."""
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Constant-time Argon2 verification (CPU-bound; call from a worker thread)."""
    try:
        return _password_hash.verify(password, password_hash)
    except Exception:  # malformed/legacy hash must never crash login
        return False


def create_access_token(
    subject: uuid.UUID,
    settings: Settings,
    *,
    expires_delta: timedelta | None = None,
) -> str:
    """Signed HS256 access token with ``sub`` = user id and ``type`` = access."""
    now = datetime.now(UTC)
    expires = expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(subject),
        "type": ACCESS_TOKEN_TYPE,
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + expires).timestamp()),
    }
    secret = settings.SECRET_KEY.get_secret_value()
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> uuid.UUID:
    """Decode an access token and return the user id.

    Raises:
        InvalidTokenError: If the signature, expiry, subject or token type is invalid.
    """
    secret = settings.SECRET_KEY.get_secret_value()
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub", "type"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError(str(exc)) from exc
    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise InvalidTokenError("bukan access token")
    try:
        return uuid.UUID(str(payload["sub"]))
    except (KeyError, ValueError) as exc:
        raise InvalidTokenError("sub tidak valid") from exc


def generate_refresh_token() -> tuple[str, str]:
    """Return ``(raw_token, sha256_hex)``; only the hash is stored."""
    raw = secrets.token_urlsafe(REFRESH_TOKEN_BYTES)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw: str) -> str:
    """SHA-256 hex digest of a raw refresh token."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
