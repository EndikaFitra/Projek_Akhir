"""Manual end-to-end scenario (TASK-26): upload -> ask -> cite -> log -> feedback.

Run against a live dev server::

    uv run python scripts_e2e_smoke.py --base http://127.0.0.1:8080

Not a pytest file: it needs a running API, real Chroma, real bge-m3 and the LLM router.
Prints a transcript and exits non-zero on the first failed assertion.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
MARKDOWN = """# BAB I KETENTUAN UMUM

## Pasal 1

(1) Mahasiswa Program Sarjana Terapan wajib menyelesaikan paling sedikit seratus empat
puluh empat satuan kredit semester untuk dapat dinyatakan lulus.

(2) Mahasiswa yang tidak menyelesaikan kewajiban tersebut dalam batas masa studi dikenai
sanksi administratif sesuai peraturan akademik yang berlaku di lingkungan perguruan tinggi.
"""


def load_env() -> None:
    """Read repo `.env` into `os.environ` without overriding existing values."""
    path = REPO / ".env"
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def step(name: str) -> None:
    print(f"\n=== {name}", flush=True)


def sse_events(response: httpx.Response) -> list[tuple[str, dict[str, object]]]:
    """Parse an SSE body into ``(event, data)`` pairs."""
    events: list[tuple[str, dict[str, object]]] = []
    event = "message"
    data: list[str] = []
    for line in response.iter_lines():
        if not line:
            if data:
                events.append((event, json.loads("\n".join(data))))
            event, data = "message", []
            continue
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].strip())
    if data:
        events.append((event, json.loads("\n".join(data))))
    return events


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8080")
    parser.add_argument("--email", default="e2e.user@pens.ac.id")
    parser.add_argument("--password", default="RahasiaE2E123")
    args = parser.parse_args()
    load_env()
    base = args.base.rstrip("/") + "/api/v1"

    with httpx.Client(timeout=300.0) as client:
        step("1. admin login")
        admin = client.post(
            f"{base}/auth/login",
            json={
                "email": os.environ["ADMIN_EMAIL"],
                "password": os.environ["ADMIN_PASSWORD"],
            },
        )
        admin.raise_for_status()
        admin_h = {"Authorization": f"Bearer {admin.json()['access_token']}"}
        print("admin ok")

        step("2. ensure a regular user exists")
        created = client.post(
            f"{base}/admin/users",
            headers=admin_h,
            json={
                "email": args.email,
                "password": args.password,
                "full_name": "E2E User",
                "role": "user",
            },
        )
        print("create user:", created.status_code)
        login = client.post(
            f"{base}/auth/login", json={"email": args.email, "password": args.password}
        )
        login.raise_for_status()
        user_h = {"Authorization": f"Bearer {login.json()['access_token']}"}

        step("3. admin uploads a markdown document")
        upload = client.post(
            f"{base}/admin/documents",
            headers=admin_h,
            files={"file": ("e2e-peraturan.md", MARKDOWN.encode(), "text/markdown")},
            data={"title": "E2E Peraturan Akademik", "category": "peraturan", "year": "2026"},
        )
        upload.raise_for_status()
        payload = upload.json()
        doc_id = payload["document"]["id"]
        job_id = payload["job_id"]
        print("document", doc_id, "job", job_id)

        step("4. poll ingestion until ready")
        status = ""
        for _ in range(120):
            detail = client.get(f"{base}/admin/documents/{doc_id}", headers=admin_h)
            detail.raise_for_status()
            status = detail.json()["status"]
            if status in {"ready", "failed"}:
                break
            time.sleep(2)
        job = detail.json().get("last_job") or {}
        print("status", status, "chunks", job.get("n_chunks"), "error", job.get("error"))
        if status != "ready":
            return 1

        step("5. chunks stored")
        chunks = client.get(
            f"{base}/admin/documents/{doc_id}/chunks", headers=admin_h, params={"size": 5}
        )
        chunks.raise_for_status()
        n_chunks = chunks.json()["total"]
        print("chunk rows", n_chunks)
        if n_chunks == 0:
            return 1

        step("6. user asks a question (SSE)")
        session = client.post(f"{base}/chat/sessions", headers=user_h, json={})
        session.raise_for_status()
        session_id = session.json()["id"]
        question = "Berapa satuan kredit semester minimal untuk lulus Program Sarjana Terapan?"
        with client.stream(
            "POST",
            f"{base}/chat/sessions/{session_id}/messages",
            headers={**user_h, "Accept": "text/event-stream"},
            json={"content": question},
        ) as stream:
            stream.raise_for_status()
            events = sse_events(stream)
        kinds = [kind for kind, _ in events]
        print("events", kinds)
        answer = "".join(str(d.get("delta", "")) for k, d in events if k == "token")
        citations = next((d for k, d in events if k == "citations"), {})
        done = next((d for k, d in events if k == "done"), {})
        print("answer:", answer[:300])
        print("citations:", json.dumps(citations, ensure_ascii=False)[:300])
        print("done:", json.dumps(done, ensure_ascii=False)[:200])
        if "done" not in kinds or not answer.strip():
            return 1

        step("7. user rates the answer")
        detail_session = client.get(f"{base}/chat/sessions/{session_id}", headers=user_h)
        detail_session.raise_for_status()
        assistant = [m for m in detail_session.json()["messages"] if m["role"] == "assistant"]
        if not assistant:
            print("no assistant message stored")
            return 1
        feedback = client.post(
            f"{base}/chat/messages/{assistant[-1]['id']}/feedback",
            headers=user_h,
            json={"rating": 1, "comment": "Jawaban sesuai peraturan."},
        )
        print("feedback", feedback.status_code)
        feedback.raise_for_status()

        step("8. admin monitoring sees the turn")
        stats = client.get(f"{base}/admin/stats", headers=admin_h)
        stats.raise_for_status()
        print("stats", json.dumps(stats.json(), ensure_ascii=False)[:400])
        convs = client.get(f"{base}/admin/conversations", headers=admin_h, params={"size": 3})
        convs.raise_for_status()
        print("conversations total", convs.json()["total"])
        if convs.json()["total"] == 0:
            return 1
        first = convs.json()["items"][0]
        convo = client.get(f"{base}/admin/conversations/{first['id']}", headers=admin_h)
        convo.raise_for_status()
        print("conversation detail keys", sorted(convo.json().keys()))

        step("9. cleanup: delete the uploaded document")
        deleted = client.delete(f"{base}/admin/documents/{doc_id}", headers=admin_h)
        print("delete", deleted.status_code)
        if deleted.status_code != 204:
            return 1

    print("\nE2E OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
