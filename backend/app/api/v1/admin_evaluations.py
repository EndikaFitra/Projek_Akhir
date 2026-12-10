"""Admin evaluation endpoints: offline imports and online RAGAS runs."""

import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query

from app.api.deps import DbSession, require_role
from app.core.config import Settings, get_settings
from app.core.errors import NotFoundError
from app.models.enums import UserRole
from app.repositories import evaluations as repo
from app.schemas.common import Page
from app.schemas.evaluations import (
    EvaluationResultOut,
    EvaluationRunDetail,
    EvaluationRunOut,
    ImportRunRequest,
    OnlineEvaluationAccepted,
    OnlineEvaluationRequest,
)
from app.services import evaluations as service
from app.workers.evaluations import run_online_in_background

router = APIRouter(
    prefix="/admin/evaluations",
    tags=["admin-evaluations"],
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)

PageNumber = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]
RunTypeFilter = Literal["offline", "online"]

OnlineRunner = Callable[[uuid.UUID], Awaitable[None]]


def get_online_runner() -> OnlineRunner:
    """Background runner for online evaluations (overridden in tests)."""
    return run_online_in_background


OnlineRunnerDep = Annotated[OnlineRunner, Depends(get_online_runner)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def _detail(run: object, results: list[EvaluationResultOut]) -> EvaluationRunDetail:
    base = EvaluationRunOut.model_validate(run)
    return EvaluationRunDetail(**base.model_dump(), results=results)


@router.get("", response_model=Page[EvaluationRunOut])
async def list_runs(
    session: DbSession,
    run_type: RunTypeFilter | None = None,
    status: str | None = None,
    page: PageNumber = 1,
    size: PageSize = 20,
) -> Page[EvaluationRunOut]:
    """Runs (offline imports and online batches), newest first."""
    items, total = await repo.list_runs(
        session, run_type=run_type, status=status, page=page, size=size
    )
    return Page[EvaluationRunOut](
        items=[EvaluationRunOut.model_validate(run) for run in items],
        total=total,
        page=page,
        size=size,
    )


@router.post("/import", response_model=EvaluationRunDetail, status_code=201)
async def import_run(
    body: ImportRunRequest, session: DbSession, settings: AppSettings
) -> EvaluationRunDetail:
    """Import `artifacts/experiments/{run_key}/summary.{json,csv}`."""
    run, _ = await service.import_summary(
        session, run_key=body.run_key, artifacts_dir=settings.ARTIFACTS_DIR
    )
    results = await repo.results_for_run(session, run.id)
    return _detail(run, [EvaluationResultOut.model_validate(row) for row in results])


@router.post("/online", response_model=OnlineEvaluationAccepted, status_code=202)
async def start_online_evaluation(
    body: OnlineEvaluationRequest,
    session: DbSession,
    settings: AppSettings,
    background: BackgroundTasks,
    runner: OnlineRunnerDep,
) -> OnlineEvaluationAccepted:
    """Evaluate the newest answers with Faithfulness & Answer Relevancy (202)."""
    run = await service.create_online_run(session, sample_size=body.sample_size, settings=settings)
    background.add_task(runner, run.id)
    return OnlineEvaluationAccepted(run=EvaluationRunOut.model_validate(run))


@router.get("/{run_id}", response_model=EvaluationRunDetail)
async def get_run(run_id: uuid.UUID, session: DbSession) -> EvaluationRunDetail:
    """Run summary plus every stored metric row."""
    run = await repo.get_run(session, run_id)
    if run is None:
        raise NotFoundError("Run evaluasi tidak ditemukan")
    results = await repo.results_for_run(session, run.id)
    return _detail(run, [EvaluationResultOut.model_validate(row) for row in results])
