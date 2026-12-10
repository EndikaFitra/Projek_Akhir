"""Chat API tests: sessions, SSE streaming, error persistence and feedback.

The RAG pipeline is a fake and the streaming session factory reuses the rolled-back test
connection, so no model, Chroma server or network access is needed.
"""

import json
import uuid
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_session_factory
from app.core.errors import ApiError
from app.core.security import hash_password
from app.main import app
from app.models.enums import MessageRole, MessageStatus, UserRole
from app.models.user import User
from app.repositories import chat as chat_repo
from app.repositories import users
from app.services.rag_pipeline import get_pipeline_provider
from rag.generation.citation import Citation
from rag.pipeline import StreamEvent, serialize_contexts
from rag.retrieval.hybrid import RetrievedChunk

PASSWORD = "rahasia123"
CONTEXT = RetrievedChunk(
    chunk_id="peraturan-akademik-2024:chunk-3",
    doc_id="peraturan-akademik-2024",
    text="Mahasiswa dapat mengambil cuti akademik paling lama dua semester.",
    metadata={"pasal": "Pasal 25", "bab": "BAB V"},
    dense_rank=1,
    bm25_rank=2,
    rrf_score=0.031,
)
CITATION = Citation(
    n=1,
    chunk_id=CONTEXT.chunk_id,
    doc_id=CONTEXT.doc_id,
    title="Peraturan Akademik 2024",
    bab="BAB V",
    pasal="Pasal 25",
    ayat="(1)",
    snippet="Mahasiswa dapat mengambil cuti akademik",
)


class FakePipeline:
    """Yields a fixed event sequence or raises a stored exception."""

    def __init__(
        self,
        events: list[StreamEvent] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.events = events or []
        self.error = error
        self.calls: list[tuple[str, list[tuple[str, str]] | None, bool]] = []

    async def astream(
        self,
        question: str,
        *,
        history: list[tuple[str, str]] | None = None,
        rewrite: bool = False,
    ) -> Any:
        self.calls.append((question, history, rewrite))
        if self.error is not None:
            raise self.error
        for event in self.events:
            yield event


def stream_events() -> list[StreamEvent]:
    return [
        StreamEvent(
            "start",
            {
                "rewritten_query": "Bagaimana prosedur cuti akademik?",
                "n_contexts": 1,
                "contexts": serialize_contexts([CONTEXT]),
            },
        ),
        StreamEvent("token", {"delta": "Berdasarkan "}),
        StreamEvent("token", {"delta": "Pasal 25 [1]."}),
        StreamEvent("citations", {"citations": [CITATION.to_dict()]}),
        StreamEvent(
            "done",
            {
                "latency_ms": {"retrieval": 10, "generation": 20, "total": 30},
                "usage": {"total_tokens": 5},
            },
        ),
    ]


class FakeProvider:
    """Stands in for `PipelineProvider` (settings + cached pipeline)."""

    def __init__(
        self,
        pipeline: FakePipeline | None = None,
        error: ApiError | None = None,
    ) -> None:
        self.settings = SimpleNamespace(LLM_MODEL="fake-model")
        self.pipeline = pipeline
        self.error = error
        self.methods: list[str] = []

    async def get(self, session: AsyncSession, method: Any) -> FakePipeline:
        self.methods.append(str(method))
        if self.error is not None:
            raise self.error
        assert self.pipeline is not None
        return self.pipeline


@dataclass
class ChatEnv:
    """What a test needs to inspect the streaming side effects."""

    factory: async_sessionmaker[AsyncSession]
    provider: FakeProvider


@pytest.fixture
def chat_env(db_session: AsyncSession, api_client: AsyncClient) -> ChatEnv:
    """Override the provider and the streaming session factory."""
    factory = async_sessionmaker(
        db_session.bind,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    provider = FakeProvider(FakePipeline(stream_events()))
    app.dependency_overrides[get_pipeline_provider] = lambda: provider
    app.dependency_overrides[get_session_factory] = lambda: factory
    return ChatEnv(factory=factory, provider=provider)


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


async def user_headers(
    client: AsyncClient, session: AsyncSession, email: str = "user@pens.ac.id"
) -> dict[str, str]:
    await make_user(session, email)
    return await login_headers(client, email)


async def new_session(
    client: AsyncClient, headers: dict[str, str], title: str | None = None
) -> dict[str, Any]:
    body = {"title": title} if title is not None else {}
    response = await client.post("/api/v1/chat/sessions", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    """Decode `event/data` frames produced by the API."""
    frames: list[tuple[str, dict[str, Any]]] = []
    for block in body.strip().split("\n\n"):
        if not block.strip():
            continue
        event = ""
        data: dict[str, Any] = {}
        for line in block.splitlines():
            if line.startswith("event: "):
                event = line.removeprefix("event: ")
            elif line.startswith("data: "):
                data = json.loads(line.removeprefix("data: "))
        frames.append((event, data))
    return frames


async def ask(
    client: AsyncClient,
    headers: dict[str, str],
    session_id: str,
    content: str = "Bagaimana prosedur cuti akademik?",
) -> list[tuple[str, dict[str, Any]]]:
    response = await client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        headers=headers,
        json={"content": content},
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    return parse_sse(response.text)


async def test_session_crud_and_auto_title(
    api_client: AsyncClient, db_session: AsyncSession, chat_env: ChatEnv
) -> None:
    headers = await user_headers(api_client, db_session)

    created = await new_session(api_client, headers)
    assert created["title"] is None
    listed = (await api_client.get("/api/v1/chat/sessions", headers=headers)).json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == created["id"]

    renamed = await api_client.patch(
        f"/api/v1/chat/sessions/{created['id']}", headers=headers, json={"title": "Cuti"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Cuti"

    await ask(api_client, headers, created["id"])
    detail = (
        await api_client.get(f"/api/v1/chat/sessions/{created['id']}", headers=headers)
    ).json()
    assert detail["title"] == "Cuti"
    assert [message["role"] for message in detail["messages"]] == ["user", "assistant"]

    other = await new_session(api_client, headers)
    deleted = await api_client.delete(f"/api/v1/chat/sessions/{other['id']}", headers=headers)
    assert deleted.status_code == 204
    missing = await api_client.get(f"/api/v1/chat/sessions/{other['id']}", headers=headers)
    assert missing.status_code == 404
    remaining = (await api_client.get("/api/v1/chat/sessions", headers=headers)).json()
    assert [item["id"] for item in remaining["items"]] == [created["id"]]


async def test_other_users_cannot_read_or_write_a_session(
    api_client: AsyncClient, db_session: AsyncSession, chat_env: ChatEnv
) -> None:
    owner = await user_headers(api_client, db_session, "owner@pens.ac.id")
    intruder = await user_headers(api_client, db_session, "intruder@pens.ac.id")
    session_id = (await new_session(api_client, owner, "Milik owner"))["id"]

    read = await api_client.get(f"/api/v1/chat/sessions/{session_id}", headers=intruder)
    ask_response = await api_client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        headers=intruder,
        json={"content": "Halo"},
    )
    rename = await api_client.patch(
        f"/api/v1/chat/sessions/{session_id}", headers=intruder, json={"title": "Bajak"}
    )
    delete = await api_client.delete(f"/api/v1/chat/sessions/{session_id}", headers=intruder)

    assert [read.status_code, ask_response.status_code, rename.status_code, delete.status_code] == [
        404,
        404,
        404,
        404,
    ]
    owned = (await api_client.get(f"/api/v1/chat/sessions/{session_id}", headers=owner)).json()
    assert owned["title"] == "Milik owner"


async def test_sse_stream_persists_answer_contexts_and_latency(
    api_client: AsyncClient, db_session: AsyncSession, chat_env: ChatEnv
) -> None:
    headers = await user_headers(api_client, db_session)
    session_id = (await new_session(api_client, headers))["id"]

    frames = await ask(api_client, headers, session_id)
    events = [event for event, _ in frames]

    assert events == ["start", "token", "token", "citations", "done"]
    assert frames[0][1]["session_id"] == session_id
    assert "".join(data["delta"] for event, data in frames if event == "token") == (
        "Berdasarkan Pasal 25 [1]."
    )
    assert frames[3][1]["citations"][0]["pasal"] == "Pasal 25"
    assert frames[4][1]["latency_ms"]["total"] == 30
    assert chat_env.provider.methods == ["hierarchical"]
    question, history, rewrite = chat_env.provider.pipeline.calls[0]
    assert question == "Bagaimana prosedur cuti akademik?"
    assert history == []
    assert rewrite is False

    detail = (await api_client.get(f"/api/v1/chat/sessions/{session_id}", headers=headers)).json()
    user_message, assistant = detail["messages"]
    assert user_message["role"] == "user"
    assert assistant["role"] == "assistant"
    assert assistant["content"] == "Berdasarkan Pasal 25 [1]."
    assert assistant["status"] == "complete"
    assert assistant["model"] == "fake-model"
    assert assistant["rewritten_query"] == "Bagaimana prosedur cuti akademik?"
    assert assistant["citations"][0]["chunk_id"] == CONTEXT.chunk_id
    assert assistant["latency_ms"] == {"retrieval": 10, "generation": 20, "total": 30}
    assert detail["title"] == "Bagaimana prosedur cuti akademik?"

    stored = await chat_repo.contexts(db_session, uuid.UUID(assistant["id"]))
    assert len(stored) == 1
    assert stored[0].chunk_id == CONTEXT.chunk_id
    assert stored[0].rank == 1
    assert stored[0].dense_rank == 1
    assert stored[0].bm25_rank == 2


async def test_second_turn_passes_history_to_the_pipeline(
    api_client: AsyncClient, db_session: AsyncSession, chat_env: ChatEnv
) -> None:
    headers = await user_headers(api_client, db_session)
    session_id = (await new_session(api_client, headers))["id"]
    await ask(api_client, headers, session_id, "Apa itu cuti akademik?")

    await ask(api_client, headers, session_id, "Berapa lama maksimalnya?")

    _, history, rewrite = chat_env.provider.pipeline.calls[1]
    assert rewrite is True
    assert history == [
        ("user", "Apa itu cuti akademik?"),
        ("assistant", "Berdasarkan Pasal 25 [1]."),
    ]


async def test_pipeline_failure_is_streamed_and_stored_as_error(
    api_client: AsyncClient, db_session: AsyncSession, chat_env: ChatEnv
) -> None:
    headers = await user_headers(api_client, db_session)
    session_id = (await new_session(api_client, headers))["id"]
    chat_env.provider.pipeline = FakePipeline(error=RuntimeError("model down"))

    frames = await ask(api_client, headers, session_id)
    events = [event for event, _ in frames]

    assert events == ["start", "error"]
    assert frames[1][1]["code"] == "LLM_ERROR"
    assert "model down" in frames[1][1]["message"]

    detail = (await api_client.get(f"/api/v1/chat/sessions/{session_id}", headers=headers)).json()
    assistant = detail["messages"][1]
    assert assistant["status"] == "error"
    assert assistant["content"] == ""
    assert (await chat_repo.contexts(db_session, uuid.UUID(assistant["id"]))) == []
    stored = await chat_repo.get_message(db_session, uuid.UUID(assistant["id"]))
    assert stored is not None
    assert stored.usage is not None
    assert stored.usage["error"]["code"] == "LLM_ERROR"


async def test_empty_knowledge_base_becomes_an_error_event(
    api_client: AsyncClient, db_session: AsyncSession, chat_env: ChatEnv
) -> None:
    headers = await user_headers(api_client, db_session)
    session_id = (await new_session(api_client, headers))["id"]
    chat_env.provider.error = ApiError(
        503, "KNOWLEDGE_BASE_EMPTY", "Belum ada dokumen aktif yang terindeks"
    )

    frames = await ask(api_client, headers, session_id)

    assert [event for event, _ in frames] == ["start", "error"]
    assert frames[1][1] == {
        "code": "KNOWLEDGE_BASE_EMPTY",
        "message": "Belum ada dokumen aktif yang terindeks",
    }
    detail = (await api_client.get(f"/api/v1/chat/sessions/{session_id}", headers=headers)).json()
    assert detail["messages"][1]["status"] == "error"
    assert detail["messages"][0]["content"] == "Bagaimana prosedur cuti akademik?"


async def test_feedback_is_upserted_and_visible_in_the_session(
    api_client: AsyncClient, db_session: AsyncSession, chat_env: ChatEnv
) -> None:
    headers = await user_headers(api_client, db_session)
    session_id = (await new_session(api_client, headers))["id"]
    await ask(api_client, headers, session_id)
    detail = (await api_client.get(f"/api/v1/chat/sessions/{session_id}", headers=headers)).json()
    assistant_id = detail["messages"][1]["id"]

    first = await api_client.post(
        f"/api/v1/chat/messages/{assistant_id}/feedback",
        headers=headers,
        json={"rating": 1, "comment": "Jawaban sesuai"},
    )
    second = await api_client.post(
        f"/api/v1/chat/messages/{assistant_id}/feedback",
        headers=headers,
        json={"rating": -1},
    )

    assert first.status_code == 200
    assert first.json() == {"rating": 1, "comment": "Jawaban sesuai"}
    assert second.status_code == 200
    assert second.json() == {"rating": -1, "comment": None}
    refreshed = (
        await api_client.get(f"/api/v1/chat/sessions/{session_id}", headers=headers)
    ).json()
    assert refreshed["messages"][1]["feedback"] == {"rating": -1, "comment": None}
    assert len(await chat_repo.contexts(db_session, uuid.UUID(assistant_id))) == 1


async def test_feedback_rejects_bad_targets_and_foreign_messages(
    api_client: AsyncClient, db_session: AsyncSession, chat_env: ChatEnv
) -> None:
    owner = await user_headers(api_client, db_session, "owner@pens.ac.id")
    intruder = await user_headers(api_client, db_session, "intruder@pens.ac.id")
    session_id = (await new_session(api_client, owner))["id"]
    await ask(api_client, owner, session_id)
    detail = (await api_client.get(f"/api/v1/chat/sessions/{session_id}", headers=owner)).json()
    user_message_id = detail["messages"][0]["id"]
    assistant_id = detail["messages"][1]["id"]

    own_question = await api_client.post(
        f"/api/v1/chat/messages/{user_message_id}/feedback", headers=owner, json={"rating": 1}
    )
    foreign = await api_client.post(
        f"/api/v1/chat/messages/{assistant_id}/feedback", headers=intruder, json={"rating": 1}
    )
    unknown = await api_client.post(
        f"/api/v1/chat/messages/{uuid.uuid4()}/feedback", headers=owner, json={"rating": 1}
    )
    invalid_rating = await api_client.post(
        f"/api/v1/chat/messages/{assistant_id}/feedback", headers=owner, json={"rating": 0}
    )

    assert own_question.status_code == 400
    assert own_question.json()["error"]["code"] == "INVALID_FEEDBACK_TARGET"
    assert foreign.status_code == 404
    assert unknown.status_code == 404
    assert invalid_rating.status_code == 422


async def test_message_rate_limit_is_enforced(
    api_client: AsyncClient, db_session: AsyncSession, chat_env: ChatEnv
) -> None:
    headers = await user_headers(api_client, db_session)
    session_id = (await new_session(api_client, headers))["id"]

    allowed = [
        (
            await api_client.post(
                f"/api/v1/chat/sessions/{session_id}/messages",
                headers=headers,
                json={"content": f"Pertanyaan {index}"},
            )
        ).status_code
        for index in range(20)
    ]
    blocked = await api_client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        headers=headers,
        json={"content": "Pertanyaan ke-21"},
    )

    assert allowed == [200] * 20
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"


async def test_chat_requires_authentication(api_client: AsyncClient, chat_env: ChatEnv) -> None:
    listed = await api_client.get("/api/v1/chat/sessions")
    created = await api_client.post("/api/v1/chat/sessions", json={})
    missing = await api_client.get(f"/api/v1/chat/sessions/{uuid.uuid4()}")

    assert [listed.status_code, created.status_code, missing.status_code] == [401, 401, 401]


async def test_validation_rejects_empty_questions(
    api_client: AsyncClient, db_session: AsyncSession, chat_env: ChatEnv
) -> None:
    headers = await user_headers(api_client, db_session)
    session_id = (await new_session(api_client, headers))["id"]

    empty = await api_client.post(
        f"/api/v1/chat/sessions/{session_id}/messages", headers=headers, json={"content": ""}
    )
    blank_title = await api_client.patch(
        f"/api/v1/chat/sessions/{session_id}", headers=headers, json={"title": ""}
    )

    assert empty.status_code == 422
    assert blank_title.status_code == 422


async def test_assistant_messages_are_created_with_streaming_status(
    api_client: AsyncClient, db_session: AsyncSession, chat_env: ChatEnv
) -> None:
    """The assistant placeholder is persisted before the stream and completed after."""
    headers = await user_headers(api_client, db_session)
    session_id = (await new_session(api_client, headers))["id"]
    await ask(api_client, headers, session_id)
    messages = await chat_repo.messages(db_session, uuid.UUID(session_id))

    assert [message.role for message in messages] == [
        MessageRole.USER,
        MessageRole.ASSISTANT,
    ]
    assert messages[1].status is MessageStatus.COMPLETE
    assert messages[1].citations[0]["n"] == 1
