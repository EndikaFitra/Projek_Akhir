"""TASK-19 hardening tests: request ids, uniform errors, CORS."""

import json

import pytest
from httpx import AsyncClient
from starlette.requests import Request

from app.core.errors import unhandled_error_handler


def request_with_state(path: str = "/boom") -> Request:
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": path,
            "headers": [],
            "query_string": b"",
            "state": {"request_id": "rid-42"},
        }
    )


async def test_request_id_is_generated_and_returned(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/tidak-ada")

    assert response.status_code == 404
    request_id = response.headers["X-Request-ID"]
    assert len(request_id) == 32
    assert all(character in "0123456789abcdef" for character in request_id)


async def test_valid_request_id_is_echoed(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/tidak-ada", headers={"X-Request-ID": "afifah-123"})

    assert response.headers["X-Request-ID"] == "afifah-123"


async def test_unsafe_request_id_is_replaced(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/tidak-ada", headers={"X-Request-ID": "bad value"})

    assert response.headers["X-Request-ID"] != "bad value"


async def test_request_log_contains_request_id(
    api_client: AsyncClient, capsys: pytest.CaptureFixture[str]
) -> None:
    await api_client.get("/api/v1/tidak-ada", headers={"X-Request-ID": "log-123"})

    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    records = [json.loads(line) for line in lines]
    completed = [entry for entry in records if entry["event"] == "request.completed"]
    assert completed
    assert completed[-1]["request_id"] == "log-123"
    assert completed[-1]["status_code"] == 404
    assert completed[-1]["path"] == "/api/v1/tidak-ada"


async def test_validation_errors_use_the_uniform_shape(
    api_client: AsyncClient,
) -> None:
    response = await api_client.post("/api/v1/auth/login", json={})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["message"] == "Data permintaan tidak valid"
    assert isinstance(body["error"]["details"], list)
    assert "detail" not in body


async def test_unknown_route_uses_the_uniform_shape(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/tidak-ada")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    assert response.json()["error"]["message"] == "Resource tidak ditemukan"


@pytest.mark.parametrize(
    ("origin", "allowed"),
    [("http://localhost:5173", True), ("http://evil.example", False)],
)
async def test_cors_whitelist(api_client: AsyncClient, origin: str, allowed: bool) -> None:
    response = await api_client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    if allowed:
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin
    else:
        assert response.status_code == 400
        assert "access-control-allow-origin" not in response.headers


async def test_unhandled_errors_return_500_with_request_id() -> None:
    response = await unhandled_error_handler(request_with_state(), RuntimeError("koneksi putus"))

    body = json.loads(response.body)
    assert response.status_code == 500
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert body["error"]["details"] == {"request_id": "rid-42"}
