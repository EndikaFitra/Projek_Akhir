"""Admin document-management tests on a migrated PostgreSQL database.

Chroma runs in ephemeral mode (no server) and the embedder/PDF parser are fakes, so the
suite exercises the real chunking + persistence code without downloading models.
"""

import hashlib
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import chromadb
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.admin_documents import get_ingestion_deps, get_job_runner
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.main import app
from app.models.enums import ChunkMethod, DocumentStatus, UserRole
from app.models.user import User
from app.repositories import documents as repo
from app.repositories import users
from app.services import ingestion
from app.services.ingestion import IngestionDeps
from rag.chunking.registry import get_chunker
from rag.config import RAGConfig
from rag.stores.bm25_store import BM25Index
from rag.stores.chroma_store import ChromaStore

PASSWORD = "rahasia123"
ADMIN_EMAIL = "admin@pens.ac.id"
MARKDOWN = (
    "# BAB I KETENTUAN UMUM\n\n"
    "## Pasal 1\n\n"
    "(1) Mahasiswa wajib mengikuti perkuliahan minimal tujuh puluh lima persen dari "
    "total pertemuan dalam satu semester.\n\n"
    "(2) Pelanggaran atas kewajiban tersebut dikenai sanksi akademik sesuai ketentuan "
    "yang berlaku di perguruan tinggi.\n"
)


class FakeEmbedder:
    """Deterministic 4-dimensional vectors (Chroma never sees the real model)."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [[1.0, float(len(text) % 7), 0.5, 0.25] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.5, 0.25]


@dataclass
class Env:
    """Everything a test needs to inspect the ingestion side effects."""

    settings: Settings
    deps: IngestionDeps
    store: ChromaStore
    embedder: FakeEmbedder
    upload_dir: Path
    artifacts_dir: Path
    pdf_calls: list[Path] = field(default_factory=list)

    def bm25(self, method: str = "hierarchical") -> Path:
        return self.artifacts_dir / "bm25" / f"{method}.pkl"


@pytest.fixture
def ingestion_env(api_client: AsyncClient, db_session: AsyncSession, tmp_path: Path) -> Env:
    """Settings, deps and runner overrides wired to tmp dirs and an ephemeral Chroma."""
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        UPLOAD_DIR=tmp_path / "uploads",
        MAX_UPLOAD_BYTES=32 * 1024,
        ARTIFACTS_DIR=tmp_path / "artifacts",
    )
    artifacts_dir = settings.ARTIFACTS_DIR
    config = RAGConfig(
        artifacts_dir=artifacts_dir,
        embedding_model="fake",
        chroma_host="ephemeral",
    )
    chroma = chromadb.PersistentClient(path=str(tmp_path / "chroma"))
    stores: dict[str, ChromaStore] = {}

    def store_factory(method: str) -> ChromaStore:
        if method not in stores:
            stores[method] = ChromaStore(method, chroma)
        return stores[method]

    embedder = FakeEmbedder()
    pdf_calls: list[Path] = []

    async def pdf_parser(path: Path) -> str:
        pdf_calls.append(path)
        return MARKDOWN

    def chunker_factory(method: str) -> Any:
        # Semantic chunking would load bge-m3; the pipeline mechanics are method agnostic.
        return get_chunker("hierarchical" if method == "semantic" else method, config)

    deps = IngestionDeps(
        config=config,
        chunker_factory=chunker_factory,
        embedder=embedder,  # type: ignore[arg-type]
        store_factory=store_factory,
        pdf_parser=pdf_parser,
    )
    env = Env(
        settings=settings,
        deps=deps,
        store=store_factory("hierarchical"),
        embedder=embedder,
        upload_dir=settings.UPLOAD_DIR,
        artifacts_dir=artifacts_dir,
        pdf_calls=pdf_calls,
    )

    async def runner(job_id: uuid.UUID) -> None:
        await ingestion.run_job(db_session, job_id=job_id, deps=deps)

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_ingestion_deps] = lambda: deps
    app.dependency_overrides[get_job_runner] = lambda: runner
    return env


async def make_user(
    session: AsyncSession,
    email: str,
    *,
    role: UserRole = UserRole.USER,
) -> User:
    user = await users.create(
        session,
        email=email,
        full_name=email.split("@")[0],
        password_hash=hash_password(PASSWORD),
        role=role,
    )
    await session.commit()
    return user


async def login_headers(client: AsyncClient, email: str) -> dict[str, str]:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def admin_headers(client: AsyncClient, session: AsyncSession) -> dict[str, str]:
    await make_user(session, ADMIN_EMAIL, role=UserRole.ADMIN)
    return await login_headers(client, ADMIN_EMAIL)


async def upload(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    filename: str = "pedoman.md",
    content: bytes = MARKDOWN.encode(),
    title: str | None = "Pedoman Akademik",
) -> Any:
    data = {"title": title} if title is not None else {}
    return await client.post(
        "/api/v1/admin/documents",
        headers=headers,
        files={"file": (filename, content, "application/octet-stream")},
        data={k: str(v) for k, v in data.items()},
    )


async def test_upload_markdown_ingests_into_chroma_and_bm25(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    headers = await admin_headers(api_client, db_session)

    response = await upload(api_client, headers)

    assert response.status_code == 202
    body = response.json()
    document_id = body["document"]["id"]
    assert body["document"]["status"] == "uploaded"
    assert body["document"]["chunking_method"] == "hierarchical"

    detail = (
        await api_client.get(f"/api/v1/admin/documents/{document_id}", headers=headers)
    ).json()
    assert detail["status"] == "ready"
    assert detail["chunk_count"] > 0
    assert detail["last_job"]["status"] == "completed"
    assert detail["last_job"]["progress"] == 100
    assert detail["last_job"]["stage"] == "ready"

    job = (await api_client.get(f"/api/v1/admin/jobs/{body['job_id']}", headers=headers)).json()
    assert job["status"] == "completed"
    assert job["error_message"] is None

    chunks = (
        await api_client.get(f"/api/v1/admin/documents/{document_id}/chunks", headers=headers)
    ).json()
    assert chunks["total"] == detail["chunk_count"]
    assert chunks["items"][0]["text"]
    assert chunks["items"][0]["n_tokens"] > 0
    assert chunks["items"][0]["pasal"] == "Pasal 1"

    assert ingestion_env.store.count() == detail["chunk_count"]
    assert (ingestion_env.upload_dir / f"{detail['sha256'][:16]}.md").is_file()

    index = BM25Index.load(ingestion_env.bm25())
    assert len(index) == detail["chunk_count"]
    assert index.search("perkuliahan", 5)


async def test_upload_pdf_uses_the_parser(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    headers = await admin_headers(api_client, db_session)

    response = await upload(
        api_client, headers, filename="sk-rektor.pdf", content=b"%PDF-1.4 halaman", title=None
    )

    assert response.status_code == 202
    assert response.json()["document"]["source_type"] == "upload_pdf"
    document_id = response.json()["document"]["id"]
    detail = (
        await api_client.get(f"/api/v1/admin/documents/{document_id}", headers=headers)
    ).json()
    assert detail["status"] == "ready"
    assert ingestion_env.pdf_calls


@pytest.mark.parametrize(
    ("filename", "content", "code"),
    [
        ("dokumen.docx", b"isi", "INVALID_FILE"),
        ("palsu.pdf", b"bukan-pdf", "INVALID_FILE"),
        ("besar.md", b"x" * (33 * 1024), "INVALID_FILE"),
    ],
)
async def test_upload_rejects_invalid_files(
    api_client: AsyncClient,
    db_session: AsyncSession,
    ingestion_env: Env,
    filename: str,
    content: bytes,
    code: str,
) -> None:
    headers = await admin_headers(api_client, db_session)

    response = await upload(api_client, headers, filename=filename, content=content)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == code


async def test_duplicate_content_is_a_conflict(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    headers = await admin_headers(api_client, db_session)
    first = await upload(api_client, headers)

    second = await upload(api_client, headers, filename="salinan.md", title="Salinan")

    assert first.status_code == 202
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "DOCUMENT_EXISTS"
    assert second.json()["error"]["details"]["document_id"] == first.json()["document"]["id"]


async def test_parse_failure_marks_job_and_document_failed(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    headers = await admin_headers(api_client, db_session)

    async def broken_parser(path: Path) -> str:
        raise RuntimeError("parser tidak tersedia")

    ingestion_env.deps = IngestionDeps(
        config=ingestion_env.deps.config,
        chunker_factory=ingestion_env.deps.chunker_factory,
        embedder=ingestion_env.deps.embedder,
        store_factory=ingestion_env.deps.store_factory,
        pdf_parser=broken_parser,
    )

    async def runner(job_id: uuid.UUID) -> None:
        await ingestion.run_job(db_session, job_id=job_id, deps=ingestion_env.deps)

    app.dependency_overrides[get_ingestion_deps] = lambda: ingestion_env.deps
    app.dependency_overrides[get_job_runner] = lambda: runner

    response = await upload(api_client, headers, filename="rusak.pdf", content=b"%PDF-1.4 rusak")

    assert response.status_code == 202
    document_id = response.json()["document"]["id"]
    detail = (
        await api_client.get(f"/api/v1/admin/documents/{document_id}", headers=headers)
    ).json()
    assert detail["status"] == "failed"
    assert "RuntimeError" in detail["error_message"]
    job = (
        await api_client.get(f"/api/v1/admin/jobs/{response.json()['job_id']}", headers=headers)
    ).json()
    assert job["status"] == "failed"
    assert job["stage"] == "failed"
    assert "parser tidak tersedia" in job["error_message"]


async def test_deactivating_removes_document_from_retrieval_indexes(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    headers = await admin_headers(api_client, db_session)
    document_id = (await upload(api_client, headers)).json()["document"]["id"]
    detail = (
        await api_client.get(f"/api/v1/admin/documents/{document_id}", headers=headers)
    ).json()

    response = await api_client.patch(
        f"/api/v1/admin/documents/{document_id}", headers=headers, json={"is_active": False}
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False
    stored = ingestion_env.store.collection.get(
        where={"doc_id": detail["doc_key"]}, include=["metadatas"]
    )
    assert stored["metadatas"]
    assert all(meta["is_active"] is False for meta in stored["metadatas"])
    assert not ingestion_env.bm25().is_file()

    reactivated = await api_client.patch(
        f"/api/v1/admin/documents/{document_id}", headers=headers, json={"is_active": True}
    )
    assert reactivated.status_code == 200
    index = BM25Index.load(ingestion_env.bm25())
    assert len(index) == detail["chunk_count"]


async def test_delete_removes_chunks_from_every_store(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    headers = await admin_headers(api_client, db_session)
    document_id = (await upload(api_client, headers)).json()["document"]["id"]

    deleted = await api_client.delete(f"/api/v1/admin/documents/{document_id}", headers=headers)
    missing = await api_client.get(f"/api/v1/admin/documents/{document_id}", headers=headers)

    assert deleted.status_code == 204
    assert missing.status_code == 404
    assert ingestion_env.store.count() == 0
    assert not ingestion_env.bm25().is_file()
    rows = await repo.list_chunks(db_session, uuid.UUID(document_id))
    assert rows[1] == 0


async def test_reindex_switches_method(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    headers = await admin_headers(api_client, db_session)
    document_id = (await upload(api_client, headers)).json()["document"]["id"]

    response = await api_client.post(
        f"/api/v1/admin/documents/{document_id}/reindex",
        headers=headers,
        json={"chunking_method": "recursive"},
    )

    assert response.status_code == 202
    detail = (
        await api_client.get(f"/api/v1/admin/documents/{document_id}", headers=headers)
    ).json()
    assert detail["chunking_method"] == "recursive"
    assert detail["status"] == "ready"
    chunks = (
        await api_client.get(
            f"/api/v1/admin/documents/{document_id}/chunks?method=recursive", headers=headers
        )
    ).json()
    assert chunks["total"] == detail["chunk_count"]
    assert all(item["method"] == "recursive" for item in chunks["items"])


async def test_replace_file_updates_content_and_digest(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    headers = await admin_headers(api_client, db_session)
    created = (await upload(api_client, headers)).json()["document"]

    replacement = "# BAB II\n\n## Pasal 9\n\n(1) Ketentuan baru tentang cuti akademik mahasiswa.\n"
    response = await api_client.put(
        f"/api/v1/admin/documents/{created['id']}/file",
        headers=headers,
        files={"file": ("baru.md", replacement.encode(), "text/markdown")},
    )

    assert response.status_code == 202
    detail = (
        await api_client.get(f"/api/v1/admin/documents/{created['id']}", headers=headers)
    ).json()
    assert detail["sha256"] != created["sha256"]
    assert detail["status"] == "ready"
    chunks = (
        await api_client.get(f"/api/v1/admin/documents/{created['id']}/chunks", headers=headers)
    ).json()
    assert chunks["total"] == detail["chunk_count"]
    assert all("cuti akademik" in item["text"] for item in chunks["items"])


async def test_reindex_is_rejected_while_a_job_runs(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    headers = await admin_headers(api_client, db_session)
    document_id = (await upload(api_client, headers)).json()["document"]["id"]
    await repo.create_job(db_session, uuid.UUID(document_id))
    await db_session.commit()

    response = await api_client.post(
        f"/api/v1/admin/documents/{document_id}/reindex", headers=headers
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "JOB_IN_PROGRESS"


async def test_list_documents_supports_filters_and_pagination(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    headers = await admin_headers(api_client, db_session)
    first = (await upload(api_client, headers)).json()["document"]
    await api_client.patch(
        f"/api/v1/admin/documents/{first['id']}", headers=headers, json={"category": "akademik"}
    )
    await upload(
        api_client,
        headers,
        content=b"# BUKU II\n\n## Pasal 3\n\n(1) Ketentuan lain mengenai beasiswa mahasiswa.\n",
        title="Buku Beasiswa",
    )

    by_title = (await api_client.get("/api/v1/admin/documents?q=beasiswa", headers=headers)).json()
    by_category = (
        await api_client.get("/api/v1/admin/documents?category=akademik", headers=headers)
    ).json()
    by_status = (
        await api_client.get("/api/v1/admin/documents?status=ready", headers=headers)
    ).json()
    paged = (await api_client.get("/api/v1/admin/documents?page=2&size=1", headers=headers)).json()

    assert by_title["total"] == 1
    assert by_title["items"][0]["title"] == "Buku Beasiswa"
    assert by_category["total"] == 1
    assert by_status["total"] == 2
    assert paged["page"] == 2 and paged["size"] == 1 and len(paged["items"]) == 1


async def test_document_endpoints_require_admin(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    await make_user(db_session, "user@pens.ac.id")
    headers = await login_headers(api_client, "user@pens.ac.id")

    listed = await api_client.get("/api/v1/admin/documents", headers=headers)
    uploaded = await upload(api_client, headers)
    anonymous = await api_client.get("/api/v1/admin/jobs/00000000-0000-0000-0000-000000000000")

    assert listed.status_code == 403
    assert uploaded.status_code == 403
    assert anonymous.status_code == 401


async def test_patch_requires_a_field(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    headers = await admin_headers(api_client, db_session)
    document_id = (await upload(api_client, headers)).json()["document"]["id"]

    response = await api_client.patch(
        f"/api/v1/admin/documents/{document_id}", headers=headers, json={}
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_BODY"


async def test_job_endpoint_reports_unknown_job(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    headers = await admin_headers(api_client, db_session)

    response = await api_client.get(
        "/api/v1/admin/jobs/00000000-0000-0000-0000-000000000000", headers=headers
    )

    assert response.status_code == 404


async def test_chunk_preview_rejects_unknown_document(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    headers = await admin_headers(api_client, db_session)

    response = await api_client.get(
        "/api/v1/admin/documents/00000000-0000-0000-0000-000000000000/chunks",
        headers=headers,
    )

    assert response.status_code == 404


async def test_statuses_are_reported_through_the_model(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env
) -> None:
    """`chunking_method`/`status` round-trip as plain strings in JSON."""
    headers = await admin_headers(api_client, db_session)
    document_id = (await upload(api_client, headers)).json()["document"]["id"]
    detail = (
        await api_client.get(f"/api/v1/admin/documents/{document_id}", headers=headers)
    ).json()
    document = await repo.get_by_id(db_session, uuid.UUID(document_id))

    assert document is not None
    assert document.status is DocumentStatus.READY
    assert document.chunking_method is ChunkMethod.HIERARCHICAL
    assert detail["status"] == "ready"
    assert len(ingestion_env.embedder.calls) == 1


async def test_corpus_import_is_idempotent(
    api_client: AsyncClient, db_session: AsyncSession, ingestion_env: Env, tmp_path: Path
) -> None:
    from app.scripts.import_corpus import import_documents
    from rag.corpus.types import CorpusDocument

    source = tmp_path / "pedoman-akademik.md"
    source.write_text(MARKDOWN, encoding="utf-8")
    corpus_doc = CorpusDocument(
        doc_id="pedoman-akademik",
        title="Pedoman Akademik",
        category="akademik",
        year=2024,
        source_file=str(source),
        source_url=None,
        sha256=hashlib.sha256(MARKDOWN.encode()).hexdigest(),
        is_regulation=True,
        duplicate_of=None,
        markdown=MARKDOWN,
    )

    first = await import_documents(
        [corpus_doc],
        [ChunkMethod.HIERARCHICAL],
        force=False,
        deps=ingestion_env.deps,
        session=db_session,
    )
    second = await import_documents(
        [corpus_doc],
        [ChunkMethod.HIERARCHICAL],
        force=False,
        deps=ingestion_env.deps,
        session=db_session,
    )
    forced = await import_documents(
        [corpus_doc],
        [ChunkMethod.HIERARCHICAL],
        force=True,
        deps=ingestion_env.deps,
        session=db_session,
    )

    assert first == {"imported": 1, "skipped": 0, "failed": 0}
    assert second == {"imported": 0, "skipped": 1, "failed": 0}
    assert forced == {"imported": 1, "skipped": 0, "failed": 0}

    document = await repo.get_by_doc_key(db_session, "pedoman-akademik")
    assert document is not None
    assert document.status is DocumentStatus.READY
    assert document.source_type.value == "corpus_md"
    chunks = await repo.list_chunks(db_session, document.id)
    assert chunks[1] == document.chunk_count
    index = BM25Index.load(ingestion_env.bm25())
    assert len(index) == document.chunk_count
