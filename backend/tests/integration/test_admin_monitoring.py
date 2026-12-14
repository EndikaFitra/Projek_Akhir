"""Admin monitoring and evaluation API tests (migrated PostgreSQL, fake evaluator)."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.admin_evaluations import get_online_runner
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.main import app
from app.models.document import Chunk, Document
from app.models.enums import ChunkMethod, DocumentStatus, MessageRole, SourceType, UserRole
from app.models.user import User
from app.repositories import chat as chat_repo
from app.repositories import documents as document_repo
from app.repositories import users
from app.services import evaluations as evaluation_service

PASSWORD = "rahasia123"


async def make_user(session: AsyncSession, email: str, *, role: UserRole = UserRole.USER) -> User:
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
    await make_user(session, "admin@pens.ac.id", role=UserRole.ADMIN)
    return await login_headers(client, "admin@pens.ac.id")


async def seed_document(
    session: AsyncSession,
    *,
    key: str,
    n_chunks: int,
    method: ChunkMethod = ChunkMethod.HIERARCHICAL,
    is_active: bool = True,
) -> Document:
    document = Document(
        doc_key=key,
        title=key.replace("-", " ").title(),
        category="akademik",
        year=2024,
        source_type=SourceType.CORPUS_MD,
        file_path=f"data/documents/{key}.md",
        sha256=(key * 64)[:64],
        chunking_method=method,
        status=DocumentStatus.READY,
        is_active=is_active,
        chunk_count=n_chunks,
    )
    await document_repo.create(session, document)
    await document_repo.replace_chunks(
        session,
        document.id,
        method,
        [
            Chunk(
                id=f"{key}-{index}",
                document_id=document.id,
                method=method,
                index=index,
                text=f"Pasal {index + 1} teks {key}",
                n_tokens=10,
                heading_path="BAB I > Pasal 1",
                bab="BAB I",
                pasal=f"Pasal {index + 1}",
                ayat="(1)",
            )
            for index in range(n_chunks)
        ],
    )
    await session.commit()
    return document


async def seed_turn(
    session: AsyncSession,
    *,
    email: str = "user@pens.ac.id",
    question: str = "Berapa lama cuti akademik?",
    answer: str = "Paling lama dua semester [1].",
    method: str = "hierarchical",
    rating: int | None = None,
    contexts: list[dict[str, Any]] | None = None,
) -> tuple[User, Any, Any]:
    user = await users.create(
        session,
        email=email,
        full_name=email.split("@")[0],
        password_hash=hash_password(PASSWORD),
    )
    chat_session = await chat_repo.create_session(session, user_id=user.id, title="Sesi uji")
    question_row = await chat_repo.create_message(
        session,
        session_id=chat_session.id,
        role=MessageRole.USER,
        content=question,
    )
    answer_row = await chat_repo.create_message(
        session,
        session_id=chat_session.id,
        role=MessageRole.ASSISTANT,
        content=answer,
        chunking_method=method,
        model="fake-model",
        latency_ms={"retrieval": 10, "generation": 20, "total": 30},
    )
    await chat_repo.replace_contexts(
        session,
        answer_row.id,
        contexts
        if contexts is not None
        else [
            {
                "chunk_id": "c1",
                "dense_rank": 1,
                "bm25_rank": 2,
                "rrf_score": 0.03,
                "text": "Mahasiswa dapat mengambil cuti akademik dua semester.",
            }
        ],
    )
    if rating is not None:
        await chat_repo.upsert_feedback(
            session,
            message_id=answer_row.id,
            user_id=user.id,
            rating=rating,
            comment=None,
        )
    await session.commit()
    return user, question_row, answer_row


async def test_stats_match_seeded_data(api_client: AsyncClient, db_session: AsyncSession) -> None:
    headers = await admin_headers(api_client, db_session)
    await seed_document(db_session, key="aktif", n_chunks=2, is_active=True)
    await seed_document(db_session, key="nonaktif", n_chunks=3, is_active=False)
    await seed_turn(db_session, email="satu@pens.ac.id", rating=1)
    await seed_turn(db_session, email="dua@pens.ac.id", rating=-1)

    response = await api_client.get("/api/v1/admin/stats", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["documents"] == 1
    assert body["chunks"] == 2
    assert body["users"] == 3  # admin + two users
    assert body["questions_today"] == 2
    assert body["avg_latency_ms"] == 30.0
    assert body["positive_feedback_ratio"] == 0.5
    assert len(body["questions_per_day"]) == 7
    assert body["questions_per_day"][-1]["count"] == 2
    assert body["questions_per_day"][-1]["date"] == datetime.now(UTC).date().isoformat()


async def test_stats_without_data_returns_zeroes(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await admin_headers(api_client, db_session)

    body = (await api_client.get("/api/v1/admin/stats", headers=headers)).json()

    assert body["documents"] == body["chunks"] == body["questions_today"] == 0
    assert body["users"] == 1
    assert body["avg_latency_ms"] is None
    assert body["positive_feedback_ratio"] is None
    assert [point["count"] for point in body["questions_per_day"]] == [0] * 7


async def test_conversations_filters_and_pagination(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await admin_headers(api_client, db_session)
    _, _, budi_answer = await seed_turn(
        db_session, email="budi@pens.ac.id", question="Apa itu cuti?", rating=1
    )
    await seed_turn(db_session, email="sari@pens.ac.id", question="Apa itu beasiswa?", rating=-1)

    all_rows = (await api_client.get("/api/v1/admin/conversations", headers=headers)).json()
    by_user = (
        await api_client.get("/api/v1/admin/conversations?user=budi", headers=headers)
    ).json()
    positive = (
        await api_client.get("/api/v1/admin/conversations?rating=1", headers=headers)
    ).json()
    negative = (
        await api_client.get("/api/v1/admin/conversations?rating=-1", headers=headers)
    ).json()
    today = (
        await api_client.get(
            f"/api/v1/admin/conversations?date_to={datetime.now(UTC).date().isoformat()}",
            headers=headers,
        )
    ).json()
    tomorrow = (datetime.now(UTC).date() + timedelta(days=1)).isoformat()
    future = (
        await api_client.get(f"/api/v1/admin/conversations?date_from={tomorrow}", headers=headers)
    ).json()
    paged = (
        await api_client.get("/api/v1/admin/conversations?page=2&size=2", headers=headers)
    ).json()

    assert all_rows["total"] == 4
    assert [item["content"] for item in all_rows["items"]][:2] == [
        "Paling lama dua semester [1].",
        "Apa itu beasiswa?",
    ]
    assert by_user["total"] == 2
    assert all(item["user_email"] == "budi@pens.ac.id" for item in by_user["items"])
    assert positive["total"] == 1
    assert positive["items"][0]["id"] == str(budi_answer.id)
    assert negative["total"] == 1
    assert today["total"] == 4
    assert future["total"] == 0
    assert paged["page"] == 2 and len(paged["items"]) == 2


async def test_conversation_detail_for_assistant_and_user_message(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await admin_headers(api_client, db_session)
    _, question_row, answer_row = await seed_turn(db_session, rating=1)

    assistant_view = (
        await api_client.get(f"/api/v1/admin/conversations/{answer_row.id}", headers=headers)
    ).json()
    user_view = (
        await api_client.get(f"/api/v1/admin/conversations/{question_row.id}", headers=headers)
    ).json()
    missing = await api_client.get(f"/api/v1/admin/conversations/{uuid.uuid4()}", headers=headers)

    assert assistant_view["message"]["rating"] == 1
    assert assistant_view["question"] == "Berapa lama cuti akademik?"
    assert assistant_view["answer"] == "Paling lama dua semester [1]."
    assert assistant_view["contexts"][0]["chunk_id"] == "c1"
    assert assistant_view["contexts"][0]["rrf_score"] == 0.03
    assert user_view["message"]["role"] == "user"
    assert user_view["question"] == "Berapa lama cuti akademik?"
    assert user_view["answer"] == "Paling lama dua semester [1]."
    assert user_view["contexts"][0]["rank"] == 1
    assert missing.status_code == 404


async def test_settings_read_and_switch_active_method(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    await seed_document(db_session, key="hier-doc", n_chunks=2)
    await seed_document(db_session, key="semantic-doc", n_chunks=1, method=ChunkMethod.SEMANTIC)
    await seed_document(
        db_session,
        key="inactive-recursive",
        n_chunks=1,
        method=ChunkMethod.RECURSIVE,
        is_active=False,
    )
    headers = await admin_headers(api_client, db_session)

    initial = await api_client.get("/api/v1/admin/settings", headers=headers)
    switched = await api_client.patch(
        "/api/v1/admin/settings", headers=headers, json={"active_chunking_method": "semantic"}
    )
    rejected = await api_client.patch(
        "/api/v1/admin/settings", headers=headers, json={"active_chunking_method": "recursive"}
    )
    refreshed = await api_client.get("/api/v1/admin/settings", headers=headers)
    invalid = await api_client.patch(
        "/api/v1/admin/settings", headers=headers, json={"active_chunking_method": "lain"}
    )

    assert initial.json() == {
        "active_chunking_method": "hierarchical",
        "available_methods": ["hierarchical", "semantic"],
    }
    assert switched.status_code == 200
    assert switched.json() == {
        "active_chunking_method": "semantic",
        "available_methods": ["hierarchical", "semantic"],
    }
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "METHOD_NOT_INDEXED"
    assert rejected.json()["error"]["details"]["available_methods"] == [
        "hierarchical",
        "semantic",
    ]
    assert refreshed.json() == {
        "active_chunking_method": "semantic",
        "available_methods": ["hierarchical", "semantic"],
    }
    assert invalid.status_code == 422


async def test_monitoring_endpoints_require_admin(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, "user@pens.ac.id")
    user = await login_headers(api_client, "user@pens.ac.id")

    forbidden = [
        await api_client.get("/api/v1/admin/stats", headers=user),
        await api_client.get("/api/v1/admin/conversations", headers=user),
        await api_client.get("/api/v1/admin/evaluations", headers=user),
        await api_client.patch(
            "/api/v1/admin/settings",
            headers=user,
            json={"active_chunking_method": "recursive"},
        ),
    ]
    anonymous = await api_client.get("/api/v1/admin/stats")

    assert [response.status_code for response in forbidden] == [403, 403, 403, 403]
    assert anonymous.status_code == 401


def write_experiment(root: Path, run_key: str, summary: dict[str, Any]) -> Path:
    directory = root / "experiments" / run_key
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (directory / "run_manifest.json").write_text(
        json.dumps(
            {
                "run_id": run_key,
                "timestamp": "2026-12-01T10:00:00+00:00",
                "methods": sorted(summary),
                "git_commit": "deadbeef",
            }
        ),
        encoding="utf-8",
    )
    return directory


async def test_import_summary_creates_and_refreshes_a_run(
    api_client: AsyncClient, db_session: AsyncSession, tmp_path: Path
) -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        ARTIFACTS_DIR=tmp_path / "artifacts",
    )
    app.dependency_overrides[get_settings] = lambda: settings
    # Login must use the overridden settings so the token is signed with the
    # same SECRET_KEY that the import endpoint will use to verify it.
    headers = await admin_headers(api_client, db_session)
    write_experiment(
        settings.ARTIFACTS_DIR,
        "run-2026-12-01",
        {
            "recursive": {"context_precision": 0.7, "faithfulness": 0.8},
            "hierarchical": {"context_precision": 0.8, "faithfulness": 0.9},
        },
    )

    created = await api_client.post(
        "/api/v1/admin/evaluations/import",
        headers=headers,
        json={"run_key": "run-2026-12-01"},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["run_type"] == "offline"
    assert body["status"] == "completed"
    assert body["methods"] == ["hierarchical", "recursive"]
    assert body["summary"]["hierarchical"]["faithfulness"] == 0.9
    assert body["config"]["git_commit"] == "deadbeef"
    assert body["started_at"].startswith("2026-12-01T10:00:00")
    assert len(body["results"]) == 2

    write_experiment(
        settings.ARTIFACTS_DIR,
        "run-2026-12-01",
        {"recursive": {"context_precision": 0.75}, "hierarchical": {"faithfulness": 0.95}},
    )
    refreshed = await api_client.post(
        "/api/v1/admin/evaluations/import",
        headers=headers,
        json={"run_key": "run-2026-12-01"},
    )

    assert refreshed.status_code == 201
    assert refreshed.json()["summary"]["hierarchical"] == {"faithfulness": 0.95}
    assert len(refreshed.json()["results"]) == 2
    listed = (
        await api_client.get("/api/v1/admin/evaluations?run_type=offline", headers=headers)
    ).json()
    assert listed["total"] == 1
    detail = (
        await api_client.get(f"/api/v1/admin/evaluations/{body['id']}", headers=headers)
    ).json()
    assert detail["summary"] == refreshed.json()["summary"]
    missing = await api_client.post(
        "/api/v1/admin/evaluations/import", headers=headers, json={"run_key": "tidak-ada"}
    )
    traversal = await api_client.post(
        "/api/v1/admin/evaluations/import", headers=headers, json={"run_key": "../rahasia"}
    )

    assert missing.status_code == 404
    assert traversal.status_code == 422


async def test_online_evaluation_writes_results(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await admin_headers(api_client, db_session)
    _, _, answer = await seed_turn(db_session)
    seen: list[dict[str, Any]] = []

    async def scorer(*, question: str, answer: str, contexts: list[str]) -> dict[str, float]:
        seen.append({"question": question, "answer": answer, "contexts": contexts})
        return {"faithfulness": 0.9, "answer_relevancy": 0.8}

    async def run_evaluation(run_id: uuid.UUID) -> None:
        await evaluation_service.run_online(db_session, run_id=run_id, evaluator=scorer)

    app.dependency_overrides[get_online_runner] = lambda: run_evaluation

    accepted = await api_client.post(
        "/api/v1/admin/evaluations/online", headers=headers, json={"sample_size": 5}
    )

    assert accepted.status_code == 202
    run_id = accepted.json()["run"]["id"]
    detail = (await api_client.get(f"/api/v1/admin/evaluations/{run_id}", headers=headers)).json()
    assert detail["run_type"] == "online"
    assert detail["status"] == "completed"
    assert detail["methods"] == ["hierarchical"]
    assert detail["summary"]["hierarchical"] == {
        "faithfulness": 0.9,
        "answer_relevancy": 0.8,
    }
    assert len(detail["results"]) == 1
    result = detail["results"][0]
    assert result["message_id"] == str(answer.id)
    assert result["metrics"]["faithfulness"] == 0.9
    assert seen == [
        {
            "question": "Berapa lama cuti akademik?",
            "answer": "Paling lama dua semester [1].",
            "contexts": ["Mahasiswa dapat mengambil cuti akademik dua semester."],
        }
    ]


async def test_online_evaluation_failure_is_recorded(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await admin_headers(api_client, db_session)
    await seed_turn(db_session)

    async def failing_scorer(
        *, question: str, answer: str, contexts: list[str]
    ) -> dict[str, float]:
        raise RuntimeError("judge tidak tersedia")

    async def run_evaluation(run_id: uuid.UUID) -> None:
        await evaluation_service.run_online(db_session, run_id=run_id, evaluator=failing_scorer)

    app.dependency_overrides[get_online_runner] = lambda: run_evaluation

    accepted = await api_client.post(
        "/api/v1/admin/evaluations/online", headers=headers, json={"sample_size": 3}
    )
    run_id = accepted.json()["run"]["id"]
    detail = (await api_client.get(f"/api/v1/admin/evaluations/{run_id}", headers=headers)).json()

    assert accepted.status_code == 202
    assert detail["status"] == "failed"
    assert detail["summary"] == {"error": "RuntimeError: judge tidak tersedia"}
    assert detail["results"] == []


async def test_online_evaluation_validates_sample_size(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await admin_headers(api_client, db_session)

    too_small = await api_client.post(
        "/api/v1/admin/evaluations/online", headers=headers, json={"sample_size": 0}
    )
    too_big = await api_client.post(
        "/api/v1/admin/evaluations/online", headers=headers, json={"sample_size": 500}
    )

    assert too_small.status_code == 422
    assert too_big.status_code == 422


async def test_unknown_evaluation_run_is_404(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await admin_headers(api_client, db_session)

    response = await api_client.get(f"/api/v1/admin/evaluations/{uuid.uuid4()}", headers=headers)

    assert response.status_code == 404
