"""The OpenAPI schema must be exportable and committed under `docs/`."""

import json
from pathlib import Path

from app.main import app
from app.openapi_export import DEFAULT_OUTPUT, export


def test_export_writes_the_application_schema(tmp_path: Path) -> None:
    path = export(tmp_path / "openapi.json")

    schema = json.loads(path.read_text(encoding="utf-8"))
    assert schema == app.openapi()
    assert "/api/v1/auth/login" in schema["paths"]
    assert "/api/v1/admin/stats" in schema["paths"]


def test_committed_openapi_document_covers_the_public_api() -> None:
    schema = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))

    assert schema["info"]["title"] == "Chatbot Peraturan Akademik API"
    assert {
        "/api/v1/auth/login",
        "/api/v1/chat/sessions",
        "/api/v1/admin/documents",
        "/api/v1/admin/evaluations",
    } <= schema["paths"].keys()
