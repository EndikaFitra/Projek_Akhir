"""Process-local runtime overrides for settings an admin can change from the UI.

Only the active chunking method is overridable today. The value is kept in memory (no
`settings` table exists yet) and therefore resets on restart; the default comes from
``$ACTIVE_CHUNKING_METHOD``.
"""

from app.models.enums import ChunkMethod

_active_method: ChunkMethod | None = None


def set_active_method(method: ChunkMethod | None) -> None:
    """Override (or clear, with ``None``) the active chunking method."""
    global _active_method
    _active_method = method


def reset() -> None:
    """Drop any override (used by tests and by a full settings reload)."""
    set_active_method(None)


def active_method(fallback: str) -> ChunkMethod:
    """Effective chunking method: runtime override first, then ``fallback``."""
    return _active_method or ChunkMethod(fallback)
