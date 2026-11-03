"""Health-check response schema."""

from typing import Literal

from pydantic import BaseModel

from app.core.config import ChunkingMethod

ComponentStatus = Literal["ok", "error"]


class HealthResponse(BaseModel):
    """Aggregated readiness of the backend's dependencies."""

    status: Literal["ok", "degraded"]
    db: ComponentStatus
    chroma: ComponentStatus
    bm25_loaded: bool
    active_method: ChunkingMethod
