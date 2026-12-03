"""Shared ORM helpers: timestamp mixin and enum column factory."""

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import DateTime, Enum, func
from sqlalchemy.orm import Mapped, mapped_column


def utcnow() -> datetime:
    """Timezone-aware UTC now (Python-side default, used before the DB round-trip)."""
    return datetime.now(UTC)


class TimestampMixin:
    """`created_at` / `updated_at` timestamptz columns defaulted to `now()`."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        server_default=func.now(),
        nullable=False,
    )


def enum_column(enum_cls: type[StrEnum], name: str) -> Enum:
    """Native PostgreSQL enum column type storing member *values* (e.g. ``admin``).

    Args:
        enum_cls: `StrEnum` subclass.
        name: PostgreSQL type name (shared by every column using the same enum).
    """
    return Enum(
        enum_cls,
        name=name,
        native_enum=True,
        values_callable=lambda cls: [member.value for member in cls],
        validate_strings=True,
    )
