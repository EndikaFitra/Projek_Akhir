"""Evaluation run schemas (docs/API_SPEC.md § 6)."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EvaluationResultOut(BaseModel):
    """One stored metric row (per method aggregate or per message)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    method: str
    question_id: str | None
    message_id: uuid.UUID | None
    metrics: dict[str, Any]


class EvaluationRunOut(BaseModel):
    """A run without its result rows."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    run_type: str
    run_key: str
    methods: list[str]
    config: dict[str, Any] | None
    summary: dict[str, Any] | None
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class EvaluationRunDetail(EvaluationRunOut):
    """A run with every stored result."""

    results: list[EvaluationResultOut] = Field(default_factory=list)


class OnlineEvaluationRequest(BaseModel):
    """`POST /admin/evaluations/online` body."""

    sample_size: int = Field(default=20, ge=1, le=100)


class ImportRunRequest(BaseModel):
    """`POST /admin/evaluations/import` body (`artifacts/experiments/{run_key}`)."""

    run_key: str = Field(min_length=1, max_length=255, pattern=r"^[\w.-]+$")


class OnlineEvaluationAccepted(BaseModel):
    """202 payload of an online evaluation request."""

    run: EvaluationRunOut
