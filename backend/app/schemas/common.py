"""Shared response schemas (pagination envelope)."""

from pydantic import BaseModel


class Page[T](BaseModel):
    """`{items, total, page, size}` envelope for list endpoints."""

    items: list[T]
    total: int
    page: int
    size: int
