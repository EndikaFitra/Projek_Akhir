"""Rate limiter shared by the API routers (slowapi)."""

import hashlib

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request


def bearer_key(request: Request) -> str:
    """Rate-limit key: a hash of the bearer token, falling back to the client address.

    Hashing keeps the token itself out of the in-memory limiter storage while still
    counting per authenticated user (docs/API_SPEC.md § 3: 20 messages/minute/user).
    """
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        return hashlib.sha256(authorization[7:].encode()).hexdigest()
    return get_remote_address(request)


limiter = Limiter(key_func=get_remote_address)
