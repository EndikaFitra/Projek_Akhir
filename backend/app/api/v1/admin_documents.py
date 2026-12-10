"""Admin document-management endpoints (docs/API_SPEC.md § 4)."""

import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Query,
    Response,
    UploadFile,
)

from app.api.deps import CurrentUser, DbSession, require_role
from app.core.config import ChunkingMethod, Settings, get_settings
from app.core.errors import ApiError, NotFoundError
from app.models.enums import ChunkMethod, DocumentStatus, UserRole
from app.repositories import documents as repo
from app.schemas.common import Page
from app.schemas.documents import (
    ChunkOut,
    DocumentAccepted,
    DocumentDetail,
    DocumentOut,
    DocumentUpdate,
    IngestionJobOut,
    ReindexRequest,
)
from app.services import ingestion
from app.services.ingestion import IngestionDeps
from app.workers.ingestion import run_job_in_background

router = APIRouter(
    prefix="/admin",
    tags=["admin-documents"],
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)

JobRunner = Callable[[uuid.UUID], Awaitable[None]]

PageNumber = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def get_ingestion_deps() -> IngestionDeps:
    """Real pipeline dependencies (tests override this dependency)."""
    return ingestion.default_deps()


def get_job_runner() -> JobRunner:
    """Callable that executes an ingestion job after the response (overridable in tests)."""
    return run_job_in_background


Deps = Annotated[IngestionDeps, Depends(get_ingestion_deps)]
Runner = Annotated[JobRunner, Depends(get_job_runner)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


async def _read_upload(file: UploadFile, settings: Settings) -> tuple[str, bytes]:
    """Read at most ``MAX_UPLOAD_BYTES + 1`` so an oversized upload fails fast."""
    content = await file.read(settings.MAX_UPLOAD_BYTES + 1)
    return file.filename or "", content


@router.get("/documents", response_model=Page[DocumentOut])
async def list_documents(
    session: DbSession,
    q: str | None = None,
    status: DocumentStatus | None = None,
    category: str | None = None,
    method: ChunkingMethod | None = None,
    page: PageNumber = 1,
    size: PageSize = 20,
) -> Page[DocumentOut]:
    """List documents with search, filters and pagination."""
    items, total = await repo.list_documents(
        session,
        q=q,
        status=status,
        category=category,
        method=ChunkMethod(method) if method is not None else None,
        page=page,
        size=size,
    )
    return Page[DocumentOut](
        items=[DocumentOut.model_validate(doc) for doc in items],
        total=total,
        page=page,
        size=size,
    )


@router.post("/documents", response_model=DocumentAccepted, status_code=202)
async def upload_document(
    background: BackgroundTasks,
    session: DbSession,
    deps: Deps,
    settings: SettingsDep,
    runner: Runner,
    actor: CurrentUser,
    file: Annotated[UploadFile, File()],
    title: Annotated[str | None, Form()] = None,
    category: Annotated[str | None, Form()] = None,
    year: Annotated[int | None, Form()] = None,
    chunking_method: Annotated[ChunkingMethod | None, Form()] = None,
) -> DocumentAccepted:
    """Store an upload and queue its ingestion (`202`)."""
    filename, content = await _read_upload(file, settings)
    document, job = await ingestion.upload_document(
        session,
        actor_id=actor.id,
        filename=filename,
        content=content,
        title=title,
        category=category,
        year=year,
        chunking_method=ChunkMethod(chunking_method) if chunking_method else None,
        deps=deps,
        settings=settings,
    )
    background.add_task(runner, job.id)
    return DocumentAccepted(document=DocumentOut.model_validate(document), job_id=job.id)


@router.get("/documents/{document_id}", response_model=DocumentDetail)
async def get_document(document_id: uuid.UUID, session: DbSession) -> DocumentDetail:
    """Document detail plus its most recent ingestion job."""
    document = await ingestion.get_document_or_404(session, document_id)
    job = await repo.latest_job(session, document_id)
    detail = DocumentDetail.model_validate(document)
    detail.last_job = IngestionJobOut.model_validate(job) if job is not None else None
    return detail


@router.put("/documents/{document_id}/file", response_model=DocumentAccepted, status_code=202)
async def replace_file(
    document_id: uuid.UUID,
    background: BackgroundTasks,
    session: DbSession,
    deps: Deps,
    settings: SettingsDep,
    runner: Runner,
    file: Annotated[UploadFile, File()],
) -> DocumentAccepted:
    """Replace the source file and queue a reindex (`202`)."""
    filename, content = await _read_upload(file, settings)
    document, job = await ingestion.replace_file(
        session,
        document_id=document_id,
        filename=filename,
        content=content,
        deps=deps,
        settings=settings,
    )
    background.add_task(runner, job.id)
    return DocumentAccepted(document=DocumentOut.model_validate(document), job_id=job.id)


@router.patch("/documents/{document_id}", response_model=DocumentOut)
async def update_document(
    document_id: uuid.UUID,
    body: DocumentUpdate,
    session: DbSession,
    deps: Deps,
) -> DocumentOut:
    """Patch metadata; `is_active=false` removes the document from retrieval."""
    if (
        body.title is None
        and body.category is None
        and body.year is None
        and body.is_active is None
    ):
        raise ApiError(422, "INVALID_BODY", "Kirim minimal satu field")
    document = await ingestion.update_document(
        session,
        document_id=document_id,
        title=body.title,
        category=body.category,
        year=body.year,
        is_active=body.is_active,
        deps=deps,
    )
    return DocumentOut.model_validate(document)


@router.delete("/documents/{document_id}", status_code=204)
async def delete_document(document_id: uuid.UUID, session: DbSession, deps: Deps) -> Response:
    """Delete the document from the database, Chroma and BM25."""
    await ingestion.delete_document(session, document_id=document_id, deps=deps)
    return Response(status_code=204)


@router.post("/documents/{document_id}/reindex", response_model=DocumentAccepted, status_code=202)
async def reindex(
    document_id: uuid.UUID,
    background: BackgroundTasks,
    session: DbSession,
    runner: Runner,
    body: ReindexRequest | None = None,
) -> DocumentAccepted:
    """Queue a reindex (optionally switching the chunking method)."""
    method = ChunkMethod(body.chunking_method) if body and body.chunking_method else None
    document, job = await ingestion.queue_reindex(session, document_id=document_id, method=method)
    background.add_task(runner, job.id)
    return DocumentAccepted(document=DocumentOut.model_validate(document), job_id=job.id)


@router.get("/documents/{document_id}/chunks", response_model=Page[ChunkOut])
async def list_chunks(
    document_id: uuid.UUID,
    session: DbSession,
    method: ChunkingMethod | None = None,
    page: PageNumber = 1,
    size: PageSize = 20,
) -> Page[ChunkOut]:
    """Paginated chunk preview for one document."""
    await ingestion.get_document_or_404(session, document_id)
    items, total = await repo.list_chunks(
        session,
        document_id,
        method=ChunkMethod(method) if method is not None else None,
        page=page,
        size=size,
    )
    return Page[ChunkOut](
        items=[ChunkOut.model_validate(row) for row in items],
        total=total,
        page=page,
        size=size,
    )


@router.get("/jobs/{job_id}", response_model=IngestionJobOut)
async def get_job(job_id: uuid.UUID, session: DbSession) -> IngestionJobOut:
    """Ingestion job status (``status``, ``stage``, ``progress``, ``error_message``)."""
    job = await repo.get_job(session, job_id)
    if job is None:
        raise NotFoundError("Job tidak ditemukan")
    return IngestionJobOut.model_validate(job)
